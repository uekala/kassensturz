import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../core/design/app_theme.dart';
import '../../core/formatting.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/networking/mobile_models.dart';
import '../../core/widgets/klar_widgets.dart';

// Verträge wie in der Weboberfläche: Vertragsdaten, Kündigungsvorgänge und die
// Recherche nach dem Kündigungsweg. Jeder Schritt einer Kündigung wird, wie im Web,
// ausdrücklich bestätigt; gesendet wird nur über die Mail-App des Handys.

String _text(dynamic value) => value == null ? '' : value.toString();
List<Map<String, dynamic>> _list(dynamic value) => value is List
    ? value.whereType<Map>().map(Map<String, dynamic>.from).toList()
    : const [];
String _path(String key) => '/api/v1/contracts/${Uri.encodeComponent(key)}';

String _when(dynamic value) {
  final parsed = value is String ? DateTime.tryParse(value) : null;
  return parsed == null ? '' : formatDate(parsed.toLocal());
}

const cancellationModes = {
  'ordinary': 'Fristgerechte Kündigung',
  'extraordinary': 'Sonderkündigung',
  'withdrawal': 'Widerruf',
};
const cancellationStates = {
  'prepared': 'Vorbereitet – Versand noch offen',
  'handed_off': 'An die Mail-App übergeben – Versand bestätigen',
  'sent': 'Von dir als versendet bestätigt – Anbieterbestätigung offen',
  'provider_confirmed': 'Eingangsbestätigung vom Anbieter erhalten',
  'aborted': 'Abgebrochen',
};

void _toast(BuildContext context, String text) {
  ScaffoldMessenger.of(context)
    ..hideCurrentSnackBar()
    ..showSnackBar(SnackBar(content: Text(text)));
}

Future<bool> _confirm(BuildContext context, String title, String body) async {
  final answer = await showDialog<bool>(
    context: context,
    builder: (context) => AlertDialog(
      title: Text(title),
      content: Text(body),
      actions: [
        TextButton(
          onPressed: () => Navigator.of(context).pop(false),
          child: const Text('Abbrechen'),
        ),
        FilledButton(
          onPressed: () => Navigator.of(context).pop(true),
          child: const Text('Ja'),
        ),
      ],
    ),
  );
  return answer ?? false;
}

/// Einen Kündigungsschritt ausdrücklich bestätigen lassen und an den Server senden.
/// Gibt die neuen Vertragsdaten zurück oder null.
Future<Map<String, dynamic>?> confirmCancellationStep(
  BuildContext context, {
  required MobileConnectionController controller,
  required String contractKey,
  required int eventId,
  required String step,
}) async {
  final (title, body, flag) = switch (step) {
    'sent' => (
      'Kündigung versendet?',
      'Bestätige nur, wenn du die E-Mail oder den Brief tatsächlich '
          'abgeschickt hast.',
      'user_confirmed_sent',
    ),
    'received' => (
      'Bestätigung erhalten?',
      'Hat der Anbieter den Eingang der Kündigung bestätigt?',
      'user_confirmed_received',
    ),
    _ => (
      'Vorgang abbrechen?',
      'Der Kündigungsvorgang wird als abgebrochen vermerkt. Der Vertrag '
          'bleibt unverändert.',
      'user_confirmed_aborted',
    ),
  };
  if (!await _confirm(context, title, body)) return null;
  final result = await controller.request(
    'POST',
    '${_path(contractKey)}/cancellations/$eventId/$step',
    body: {flag: true},
    reload: true,
  );
  if (!context.mounted) return null;
  if (result.error != null) {
    _toast(context, result.error!);
    return null;
  }
  _toast(context, switch (step) {
    'sent' => 'Versand von dir bestätigt und vermerkt',
    'received' => 'Anbieterbestätigung vermerkt',
    _ => 'Kündigungsvorgang abgebrochen',
  });
  final details = result.data?['details'];
  return details is Map ? Map<String, dynamic>.from(details) : null;
}

/// Vertragsdaten, Kündigungsverlauf und Anbieterrecherche eines Vertrags.
class ContractDetailPage extends StatefulWidget {
  const ContractDetailPage({
    required this.controller,
    required this.contractKey,
    required this.name,
    super.key,
  });

  final MobileConnectionController controller;
  final String contractKey;
  final String name;

  @override
  State<ContractDetailPage> createState() => _ContractDetailPageState();
}

class _ContractDetailPageState extends State<ContractDetailPage> {
  final _name = TextEditingController();
  final _customer = TextEditingController();
  final _notice = TextEditingController();
  final _email = TextEditingController();
  final _address = TextEditingController();
  final _notes = TextEditingController();
  String? _contractEnd;
  String? _cancelEffective;
  Map<String, dynamic>? _data;
  String? _error;
  bool _busy = false;
  Map<String, dynamic>? _research;
  final Map<int, String> _checks = {};

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    for (final c in [_name, _customer, _notice, _email, _address, _notes]) {
      c.dispose();
    }
    super.dispose();
  }

  void _apply(Map<String, dynamic> data) {
    _data = data;
    _name.text = _text(data['name']);
    _customer.text = _text(data['customer_no']);
    _notice.text = _text(data['notice_months']);
    _email.text = _text(data['provider_email']);
    _address.text = _text(data['provider_address']);
    _notes.text = _text(data['notes']);
    _contractEnd = data['contract_end'] as String?;
    _cancelEffective = data['cancel_effective'] as String?;
  }

  Future<void> _load() async {
    final result = await widget.controller.request(
      'GET',
      '${_path(widget.contractKey)}/details',
    );
    if (!mounted) return;
    setState(() {
      _error = result.error;
      if (result.data != null) _apply(result.data!);
    });
  }

  Future<void> _save() async {
    final notice = _notice.text.trim();
    final months = notice.isEmpty ? null : int.tryParse(notice);
    if (notice.isNotEmpty && months == null) {
      _toast(context, 'Die Kündigungsfrist ist eine Zahl von Monaten.');
      return;
    }
    setState(() => _busy = true);
    final body = <String, dynamic>{
      'name': _name.text.trim(),
      'customer_no': _customer.text.trim(),
      'notice_months': months,
      'contract_end': _contractEnd,
      'provider_email': _email.text.trim(),
      'provider_address': _address.text.trim(),
      'notes': _notes.text.trim(),
      if (_data?['status'] == 'cancelled') 'cancel_effective': _cancelEffective,
    };
    final result = await widget.controller.request(
      'PUT',
      '${_path(widget.contractKey)}/details',
      body: body,
      reload: true,
    );
    if (!mounted) return;
    setState(() {
      _busy = false;
      if (result.data != null) _apply(result.data!);
    });
    _toast(context, result.error ?? 'Vertrag gespeichert');
  }

  Future<void> _pickDate(String? current, ValueChanged<String?> done) async {
    final now = DateTime.now();
    final picked = await showDatePicker(
      context: context,
      initialDate: DateTime.tryParse(current ?? '') ?? now,
      firstDate: DateTime(now.year - 10),
      lastDate: DateTime(now.year + 15),
    );
    if (picked != null && mounted) setState(() => done(formatIsoDate(picked)));
  }

  Future<void> _step(int eventId, String step) async {
    final details = await confirmCancellationStep(
      context,
      controller: widget.controller,
      contractKey: widget.contractKey,
      eventId: eventId,
      step: step,
    );
    if (details != null && mounted) setState(() => _apply(details));
  }

  Future<void> _runResearch() async {
    setState(() {
      _busy = true;
      _checks.clear();
    });
    final result = await widget.controller.request(
      'POST',
      '${_path(widget.contractKey)}/research',
    );
    if (!mounted) return;
    setState(() {
      _busy = false;
      _research = result.data;
    });
    if (result.error != null) _toast(context, result.error!);
  }

  Future<void> _checkPage(int index, String url) async {
    setState(() => _checks[index] = 'Rufe die öffentliche Seite ab …');
    final result = await widget.controller.request(
      'POST',
      '${_path(widget.contractKey)}/page-evidence',
      body: {'url': url},
    );
    if (!mounted) return;
    final data = result.data;
    final emails = (data?['emails_found'] as List?)?.join(', ') ?? '';
    setState(
      () => _checks[index] =
          result.error ??
          'Seitentitel: ${_text(data?['page_title']).isEmpty ? 'keiner' : data!['page_title']}'
              ' · E-Mail-Hinweise: ${emails.isEmpty ? 'keine' : emails}'
              ' · NICHT VERIFIZIERT',
    );
  }

  Future<void> _saveSources(List<Map<String, dynamic>> sources) async {
    final result = await widget.controller.request(
      'PUT',
      '${_path(widget.contractKey)}/contact',
      body: {'sources': sources},
    );
    if (!mounted) return;
    if (result.data != null) setState(() => _apply(result.data!));
    _toast(
      context,
      result.error ?? 'Quellen gespeichert – Kontaktdaten bleiben ungeprüft',
    );
  }

  Future<void> _takeOver(
    List<Map<String, dynamic>> sources,
    Map<String, dynamic> source,
  ) async {
    final values = await showModalBottomSheet<Map<String, dynamic>>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (_) => _ContactSheet(source: source),
    );
    if (values == null || !mounted) return;
    setState(() => _busy = true);
    final result = await widget.controller.request(
      'POST',
      '${_path(widget.contractKey)}/contact/confirm',
      body: {
        ...values,
        'sources': sources,
        'source_url': source['url'],
        'user_confirmed': true,
      },
      reload: true,
    );
    if (!mounted) return;
    setState(() {
      _busy = false;
      final details = result.data?['details'];
      if (details is Map) _apply(Map<String, dynamic>.from(details));
    });
    _toast(context, result.error ?? 'Kontaktangaben geprüft und gespeichert');
  }

  Widget _field(
    TextEditingController controller,
    String label, {
    TextInputType? type,
    int lines = 1,
  }) => Padding(
    padding: const EdgeInsets.only(bottom: 10),
    child: TextField(
      controller: controller,
      keyboardType: type,
      minLines: lines,
      maxLines: lines,
      decoration: InputDecoration(labelText: label),
    ),
  );

  Widget _dateRow(String label, String? value, ValueChanged<String?> set) =>
      Padding(
        padding: const EdgeInsets.only(bottom: 10),
        child: Row(
          children: [
            Expanded(child: Text(label)),
            TextButton(
              onPressed: _busy ? null : () => _pickDate(value, set),
              child: Text(value == null ? 'Datum wählen' : _when(value)),
            ),
            if (value != null)
              IconButton(
                tooltip: 'Datum entfernen',
                onPressed: _busy ? null : () => setState(() => set(null)),
                icon: const Icon(Icons.clear),
              ),
          ],
        ),
      );

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    final data = _data;
    final events = _list(data?['events']);
    final contact = data?['contact'] is Map
        ? Map<String, dynamic>.from(data!['contact'] as Map)
        : null;
    final sources = _list(_research?['results']);
    return Scaffold(
      appBar: AppBar(title: Text(widget.name)),
      body: data == null
          ? Center(
              child: _error == null
                  ? const CircularProgressIndicator()
                  : Padding(
                      padding: const EdgeInsets.all(24),
                      child: QuietMessage(_error!),
                    ),
            )
          : ListView(
              padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
              children: [
                const SectionTitle('Vertragsdaten'),
                _field(_name, 'Name'),
                _field(_customer, 'Kunden- oder Vertragsnummer'),
                _field(
                  _notice,
                  'Kündigungsfrist in Monaten',
                  type: TextInputType.number,
                ),
                _dateRow(
                  'Vertragsende oder Verlängerung am',
                  _contractEnd,
                  (v) => _contractEnd = v,
                ),
                _field(
                  _email,
                  'E-Mail des Anbieters',
                  type: TextInputType.emailAddress,
                ),
                _field(_address, 'Anschrift des Anbieters', lines: 3),
                if (data['status'] == 'cancelled')
                  _dateRow(
                    'Letzte Zahlung bis einschließlich',
                    _cancelEffective,
                    (v) => _cancelEffective = v,
                  ),
                _field(_notes, 'Notizen', lines: 2),
                FilledButton(
                  onPressed: _busy ? null : _save,
                  child: const Text('Speichern'),
                ),
                const SizedBox(height: 24),
                const SectionTitle('Kündigungsverlauf'),
                if (events.isEmpty)
                  const QuietMessage(
                    'Bisher keine Kündigungsvorgänge. Einen Vorgang beginnst du '
                    'mit „Kündigungsschreiben“ und „E-Mail öffnen“.',
                  ),
                for (final event in events)
                  _Spaced(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Text(
                          cancellationModes[event['mode']] ?? 'Kündigung',
                          style: textTheme.titleSmall,
                        ),
                        Text(
                          cancellationStates[event['status']] ??
                              _text(event['status']),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          [
                            'Erstellt ${_when(event['prepared_at'])}',
                            if (event['user_confirmed_sent_at'] != null)
                              'versendet ${_when(event['user_confirmed_sent_at'])}',
                            if (event['provider_confirmed_at'] != null)
                              'bestätigt ${_when(event['provider_confirmed_at'])}',
                            if (event['aborted_at'] != null)
                              'abgebrochen ${_when(event['aborted_at'])}',
                          ].join(' · '),
                          style: textTheme.bodySmall,
                        ),
                        Wrap(
                          spacing: 8,
                          children: [
                            if (event['status'] == 'handed_off')
                              TextButton(
                                onPressed: () =>
                                    _step(event['id'] as int, 'sent'),
                                child: const Text('Versand bestätigen'),
                              ),
                            if (event['status'] == 'sent')
                              TextButton(
                                onPressed: () =>
                                    _step(event['id'] as int, 'received'),
                                child: const Text(
                                  'Bestätigung vom Anbieter erhalten',
                                ),
                              ),
                            if (event['status'] == 'prepared' ||
                                event['status'] == 'handed_off')
                              TextButton(
                                onPressed: () =>
                                    _step(event['id'] as int, 'abort'),
                                style: TextButton.styleFrom(
                                  foregroundColor: klar.warn,
                                ),
                                child: const Text('Vorgang abbrechen'),
                              ),
                          ],
                        ),
                      ],
                    ),
                  ),
                const SizedBox(height: 24),
                const SectionTitle('Kündigungsweg'),
                if (contact != null)
                  Text(
                    [
                      contact['status'] == 'verified'
                          ? 'Von dir geprüft'
                          : 'Ungeprüft',
                      if (_text(contact['email']).isNotEmpty) contact['email'],
                      if (_text(contact['cancellation_url']).isNotEmpty)
                        contact['cancellation_url'],
                    ].join(' · '),
                    style: textTheme.bodySmall,
                  ),
                const SizedBox(height: 8),
                OutlinedButton.icon(
                  onPressed: _busy ? null : _runResearch,
                  icon: const Icon(Icons.travel_explore),
                  label: const Text('Anbieter recherchieren'),
                ),
                if (_research != null) ...[
                  const SizedBox(height: 10),
                  Text(
                    sources.isEmpty
                        ? 'Keine Suchtreffer gefunden.'
                        : 'Gefundene Suchtreffer – noch nicht verifiziert',
                    style: textTheme.titleSmall,
                  ),
                  for (var i = 0; i < sources.length; i++)
                    _Spaced(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          Text(
                            _text(sources[i]['title']),
                            style: textTheme.titleSmall,
                          ),
                          Text(
                            '${_text(sources[i]['domain'])} · '
                            '${_text(sources[i]['snippet'])}',
                            style: textTheme.bodySmall,
                          ),
                          if (_checks[i] != null)
                            Text(_checks[i]!, style: textTheme.bodySmall),
                          Wrap(
                            spacing: 4,
                            children: [
                              TextButton(
                                onPressed: () {
                                  final uri = Uri.tryParse(
                                    _text(sources[i]['url']),
                                  );
                                  if (uri != null && uri.scheme == 'https') {
                                    launchUrl(
                                      uri,
                                      mode: LaunchMode.externalApplication,
                                    );
                                  }
                                },
                                child: const Text('Öffnen'),
                              ),
                              TextButton(
                                onPressed: () =>
                                    _checkPage(i, _text(sources[i]['url'])),
                                child: const Text('Seite sicher prüfen'),
                              ),
                              TextButton(
                                onPressed: _busy
                                    ? null
                                    : () => _takeOver(sources, sources[i]),
                                child: const Text('Kontakt übernehmen'),
                              ),
                            ],
                          ),
                        ],
                      ),
                    ),
                  if (sources.isNotEmpty)
                    TextButton(
                      onPressed: () => _saveSources(sources),
                      child: const Text('Quellen als ungeprüft speichern'),
                    ),
                  if (_text(_research?['notice']).isNotEmpty)
                    Text(
                      _text(_research?['notice']),
                      style: textTheme.bodySmall,
                    ),
                ],
              ],
            ),
    );
  }
}

/// Kontaktangaben aus einer selbst geprüften Quelle eintragen.
class _ContactSheet extends StatefulWidget {
  const _ContactSheet({required this.source});

  final Map<String, dynamic> source;

  @override
  State<_ContactSheet> createState() => _ContactSheetState();
}

class _ContactSheetState extends State<_ContactSheet> {
  final _email = TextEditingController();
  final _address = TextEditingController();
  final _url = TextEditingController();
  bool _checked = false;
  String? _error;

  @override
  void dispose() {
    _email.dispose();
    _address.dispose();
    _url.dispose();
    super.dispose();
  }

  void _submit() {
    final values = {
      'email': _email.text.trim(),
      'postal_address': _address.text.trim(),
      'cancellation_url': _url.text.trim(),
    };
    if (values.values.every((v) => v.isEmpty)) {
      setState(() => _error = 'Bitte mindestens eine Kontaktangabe eintragen.');
      return;
    }
    if (!_checked) {
      setState(() => _error = 'Bitte bestätige zuerst deine eigene Prüfung.');
      return;
    }
    Navigator.of(context).pop(values);
  }

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    return Padding(
      padding: EdgeInsets.fromLTRB(
        20,
        0,
        20,
        20 + MediaQuery.viewInsetsOf(context).bottom,
      ),
      child: SingleChildScrollView(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text('Kontakt übernehmen', style: textTheme.titleLarge),
            Text(
              'Quelle: ${_text(widget.source['domain'])}',
              style: textTheme.bodySmall,
            ),
            const SizedBox(height: 12),
            TextField(
              controller: _email,
              keyboardType: TextInputType.emailAddress,
              decoration: const InputDecoration(
                labelText: 'Kündigungs-E-Mail (optional)',
              ),
            ),
            TextField(
              controller: _address,
              minLines: 2,
              maxLines: 3,
              decoration: const InputDecoration(
                labelText: 'Postanschrift (optional)',
              ),
            ),
            TextField(
              controller: _url,
              keyboardType: TextInputType.url,
              decoration: const InputDecoration(
                labelText: 'Direkter Kündigungslink (optional)',
              ),
            ),
            CheckboxListTile(
              contentPadding: EdgeInsets.zero,
              value: _checked,
              onChanged: (v) => setState(() => _checked = v ?? false),
              title: const Text(
                'Ich habe diese Angaben selbst auf der Anbieterquelle '
                'geprüft.',
              ),
            ),
            if (_error != null)
              Text(
                _error!,
                style: textTheme.bodySmall?.copyWith(
                  color: KlarColors.of(context).warn,
                ),
              ),
            const SizedBox(height: 8),
            FilledButton(
              onPressed: _submit,
              child: const Text('Geprüfte Kontaktdaten übernehmen'),
            ),
          ],
        ),
      ),
    );
  }
}

/// Ausgeblendete Zahlungen, die man wieder einblenden kann.
class HiddenContractsPage extends StatefulWidget {
  const HiddenContractsPage({required this.controller, super.key});

  final MobileConnectionController controller;

  @override
  State<HiddenContractsPage> createState() => _HiddenContractsPageState();
}

class _HiddenContractsPageState extends State<HiddenContractsPage> {
  List<Map<String, dynamic>>? _items;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final result = await widget.controller.request(
      'GET',
      '/api/v1/contracts/hidden',
    );
    if (!mounted) return;
    setState(() {
      _error = result.error;
      _items = _list(result.data?['items']);
    });
  }

  Future<void> _show(Map<String, dynamic> item) async {
    final error = await widget.controller.updateContract(_text(item['key']), {
      'status': 'detected',
    });
    if (!mounted) return;
    _toast(context, error ?? 'Wieder eingeblendet');
    if (error == null) await _load();
  }

  @override
  Widget build(BuildContext context) {
    final items = _items;
    return Scaffold(
      appBar: AppBar(title: const Text('Ausgeblendete Zahlungen')),
      body: items == null
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
              children: [
                if (_error != null) QuietMessage(_error!),
                if (items.isEmpty && _error == null)
                  const QuietMessage('Keine ausgeblendeten Zahlungen.'),
                for (final item in items)
                  EntryRow(
                    title: _text(item['name']),
                    detail: _text(item['interval']),
                    amount: formatSignedEuro(
                      (item['amount_cents'] as int? ?? 0) / 100,
                    ),
                    positive: (item['amount_cents'] as int? ?? 0) > 0,
                    onTap: () => _show(item),
                    badge: 'einblenden',
                  ),
              ],
            ),
    );
  }
}

/// Ein umrandeter Block mit etwas Abstand darunter.
class _Spaced extends StatelessWidget {
  const _Spaced({required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: 8),
    child: OutlinedPanel(child: child),
  );
}
