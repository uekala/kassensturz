import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../core/design/app_theme.dart';
import '../../core/formatting.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/widgets/klar_widgets.dart';
import 'finanzguru_page.dart';
import 'statement_import.dart';

// Konten und Import wie in der Weboberfläche: Bankverbindungen über Open Banking,
// Eingangsordner, Dateien mit eigener Spaltenzuordnung, Umstieg von
// Finanzguru, ausgeblendete Konten. Der Open-Banking-Schlüssel und
// FinTS-Zugänge mit Bank-PIN bleiben bewusst in der Weboberfläche.

String _text(dynamic value) => value == null ? '' : value.toString();
List<Map<String, dynamic>> _list(dynamic value) => value is List
    ? value.whereType<Map>().map(Map<String, dynamic>.from).toList()
    : const [];

void _toast(BuildContext context, String text) {
  ScaffoldMessenger.of(context)
    ..hideCurrentSnackBar()
    ..showSnackBar(SnackBar(content: Text(text)));
}

Future<bool> _confirm(
  BuildContext context,
  String title,
  String body, {
  String yes = 'Ja',
}) async {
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
          child: Text(yes),
        ),
      ],
    ),
  );
  return answer ?? false;
}

/// Öffnet zur gelesenen Datei die passende Seite: Finanzguru-Umzug oder
/// Spaltenzuordnung.
Future<void> openAnalysis(
  BuildContext context,
  MobileConnectionController controller,
  Map<String, dynamic> analysis,
) => Navigator.of(context).push(
  MaterialPageRoute<void>(
    builder: (_) => analysis['kind'] == 'finanzguru'
        ? FinanzguruPage(controller: controller, analysis: analysis)
        : ImportMappingPage(controller: controller, analysis: analysis),
  ),
);

/// Eine Datei wählen und mit eigener Spaltenzuordnung importieren.
Future<void> importWithMapping(
  BuildContext context,
  MobileConnectionController controller, {
  PickedStatement? file,
  StatementPicker picker = pickStatementFile,
}) async {
  var chosen = file;
  if (chosen == null) {
    try {
      chosen = await picker();
    } on Object {
      chosen = null;
    }
  }
  if (chosen == null || !context.mounted) return;
  final result = await controller.analyzeImport(chosen.name, chosen.bytes);
  if (!context.mounted) return;
  if (result.data == null) {
    _toast(context, result.error ?? 'Die Datei ließ sich nicht lesen.');
    return;
  }
  await openAnalysis(context, controller, result.data!);
}

/// Kachelseite „Konten & Import“ in der Verwaltung.
class KontenImportPage extends StatefulWidget {
  const KontenImportPage({required this.controller, this.openUrl, super.key});

  final MobileConnectionController controller;

  /// Öffnet die Seite der Bank; in Tests ersetzt.
  final Future<bool> Function(Uri url)? openUrl;

  @override
  State<KontenImportPage> createState() => _KontenImportPageState();
}

class _KontenImportPageState extends State<KontenImportPage> {
  Map<String, dynamic>? _banks;
  Map<String, dynamic>? _inbox;
  List<Map<String, dynamic>> _hidden = const [];
  String? _error;
  bool _busy = false;

  MobileConnectionController get _c => widget.controller;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final banks = _c.canConnectBanks
        ? await _c.request('GET', '/api/v1/banks')
        : null;
    final inbox = _c.canUseInbox
        ? await _c.request('GET', '/api/v1/inbox')
        : null;
    final hidden = _c.canDeleteAccounts
        ? await _c.request('GET', '/api/v1/accounts/hidden')
        : null;
    if (!mounted) return;
    setState(() {
      _banks = banks?.data;
      _inbox = inbox?.data;
      _hidden = _list(hidden?.data?['items']);
      _error = banks?.error ?? inbox?.error ?? hidden?.error;
    });
  }

  Future<void> _run(
    String method,
    String path,
    String done, {
    Map<String, dynamic>? body,
  }) async {
    setState(() => _busy = true);
    final result = await _c.request(method, path, body: body, reload: true);
    if (!mounted) return;
    setState(() => _busy = false);
    _toast(context, result.error ?? done);
    await _load();
  }

  Future<void> _disconnect(Map<String, dynamic> session) async {
    final ok = await _confirm(
      context,
      'Bankverbindung trennen?',
      'Die Freigabe für ${_text(session['name'])} endet. Konten und '
          'Buchungen bleiben, werden aber nicht mehr abgerufen.',
      yes: 'Trennen',
    );
    if (!ok || !mounted) return;
    await _run(
      'DELETE',
      '/api/v1/banks/${session['id']}',
      'Bankverbindung getrennt',
    );
  }

  Future<void> _connect() async {
    final connected = await Navigator.of(context).push<bool>(
      MaterialPageRoute(
        builder: (_) =>
            BankConnectPage(controller: _c, openUrl: widget.openUrl),
      ),
    );
    if (connected == true && mounted) await _load();
  }

  Future<void> _importInbox(String filename) async {
    setState(() => _busy = true);
    final result = await _c.request(
      'POST',
      '/api/v1/inbox/analyze',
      body: {'filename': filename},
    );
    if (!mounted) return;
    setState(() => _busy = false);
    if (result.data == null) {
      _toast(context, result.error ?? 'Die Datei ließ sich nicht lesen.');
      return;
    }
    await openAnalysis(context, _c, result.data!);
    if (mounted) await _load();
  }

  Future<void> _deleteInbox(String filename) async {
    final ok = await _confirm(
      context,
      'Datei löschen?',
      '„$filename“ wird aus dem Eingangsordner gelöscht.',
      yes: 'Löschen',
    );
    if (!ok || !mounted) return;
    await _run(
      'DELETE',
      '/api/v1/inbox/${Uri.encodeComponent(filename)}',
      'Datei gelöscht',
    );
  }

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final klar = KlarColors.of(context);
    final sessions = _list(_banks?['sessions']);
    final files = _list(_inbox?['files']);
    final recent = _list(_inbox?['recent']);
    return Scaffold(
      appBar: AppBar(title: const Text('Konten & Import')),
      body: RefreshIndicator(
        onRefresh: _load,
        child: ListView(
          padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
          children: [
            if (_error != null)
              Text(
                _error!,
                style: textTheme.bodySmall?.copyWith(color: klar.warn),
              ),
            if (_c.canMoveFromFinanzguru) ...[
              const SectionTitle('Mit Finanzguru abgleichen'),
              Text(
                'Den Export aus Finanzguru (Excel oder CSV) wählen. „Nur '
                'abgleichen“ zeigt, ob Kassensturz alles hat – ohne etwas zu '
                'ändern. Auf derselben Seite kannst du die Buchungen auch '
                'übernehmen.',
                style: textTheme.bodySmall,
              ),
              const SizedBox(height: 8),
              OutlinedButton.icon(
                onPressed: _busy
                    ? null
                    : () async {
                        await importWithMapping(context, _c);
                        if (mounted) await _load();
                      },
                icon: const Icon(Icons.compare_arrows_rounded),
                label: const Text('Finanzguru-Export wählen'),
              ),
              const SizedBox(height: 24),
            ],
            if (_c.canConnectBanks) ...[
              const SectionTitle('Bankverbindungen (Open Banking)'),
              if (_banks != null && _banks!['configured'] != true)
                const QuietMessage(
                  'Open Banking ist noch nicht eingerichtet. Den Zugang '
                  'richtest du einmal in der Weboberfläche ein.',
                ),
              for (final s in sessions)
                EntryRow(
                  title: _text(s['name']),
                  detail: [
                    if (s['status'] != 'active') 'abgelaufen',
                    if (s['days_left'] is int) 'noch ${s['days_left']} Tage',
                    _list(s['accounts']).map((a) => a['name']).join(', '),
                  ].where((t) => t.isNotEmpty).join(' · '),
                  amount: '',
                  badge: 'trennen',
                  onTap: _busy ? null : () => _disconnect(s),
                ),
              if (_banks?['configured'] == true)
                OutlinedButton.icon(
                  onPressed: _busy ? null : _connect,
                  icon: const Icon(Icons.account_balance_rounded),
                  label: const Text('Bank verbinden'),
                ),
              const SizedBox(height: 24),
            ],
            if (_c.canUseInbox) ...[
              SectionTitle(
                'Eingangsordner',
                action: 'Jetzt prüfen',
                onAction: _busy
                    ? null
                    : () => _run(
                        'POST',
                        '/api/v1/inbox/scan',
                        'Eingangsordner geprüft',
                      ),
              ),
              if (_inbox != null && _inbox!['available'] != true)
                const QuietMessage('Der Eingangsordner ist nicht erreichbar.'),
              if (_inbox?['available'] == true && files.isEmpty)
                const QuietMessage('Keine Dateien, die auf dich warten.'),
              for (final f in files)
                OutlinedPanel(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Text(_text(f['filename']), style: textTheme.titleSmall),
                      Text(
                        [
                          _text(f['format']),
                          if (f['count'] is int) '${f['count']} Buchungen',
                          _text(f['message']),
                        ].where((t) => t.isNotEmpty).join(' · '),
                        style: textTheme.bodySmall,
                      ),
                      Wrap(
                        spacing: 8,
                        children: [
                          TextButton(
                            onPressed: _busy
                                ? null
                                : () => _importInbox(_text(f['filename'])),
                            child: const Text('Importieren'),
                          ),
                          TextButton(
                            onPressed: _busy
                                ? null
                                : () => _deleteInbox(_text(f['filename'])),
                            style: TextButton.styleFrom(
                              foregroundColor: klar.warn,
                            ),
                            child: const Text('Löschen'),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
              for (final r in recent)
                Text(
                  '${_text(r['filename'])} → ${_text(r['account'])}: '
                  '${r['added'] ?? 0} neu',
                  style: textTheme.bodySmall,
                ),
              const SizedBox(height: 24),
            ],
            if (_c.canMapImport) ...[
              const SectionTitle('Datei mit Spaltenzuordnung'),
              Text(
                'Für CSV-Dateien, die Kassensturz noch nicht kennt. Die '
                'Zuordnung wird gemerkt; danach geht derselbe Export auch '
                'über den normalen Import.',
                style: textTheme.bodySmall,
              ),
              const SizedBox(height: 8),
              OutlinedButton.icon(
                onPressed: _busy
                    ? null
                    : () async {
                        await importWithMapping(context, _c);
                        if (mounted) await _load();
                      },
                icon: const Icon(Icons.table_chart_outlined),
                label: const Text('Datei wählen'),
              ),
              const SizedBox(height: 24),
            ],
            if (_c.canDeleteAccounts && _hidden.isNotEmpty) ...[
              const SectionTitle('Ausgeblendete Konten'),
              for (final a in _hidden)
                EntryRow(
                  title: _text(a['name']),
                  detail: _text(a['kind']),
                  amount: formatSignedEuro(
                    (a['balance_cents'] as int? ?? 0) / 100,
                  ),
                  badge: 'einblenden',
                  onTap: _busy
                      ? null
                      : () => _run(
                          'POST',
                          '/api/v1/accounts/${a['id']}/show',
                          'Konto wieder eingeblendet',
                        ),
                ),
            ],
          ],
        ),
      ),
    );
  }
}

/// Spalten einer Datei den Feldern zuordnen, Vorschau ansehen, importieren.
class ImportMappingPage extends StatefulWidget {
  const ImportMappingPage({
    required this.controller,
    required this.analysis,
    super.key,
  });

  final MobileConnectionController controller;
  final Map<String, dynamic> analysis;

  @override
  State<ImportMappingPage> createState() => _ImportMappingPageState();
}

class _ImportMappingPageState extends State<ImportMappingPage> {
  late Map<String, dynamic> _res = widget.analysis;
  late Map<String, dynamic> _mapping = Map<String, dynamic>.from(
    (widget.analysis['mapping'] as Map?) ?? const {},
  );
  int? _accountId;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    final suggested = widget.analysis['account_id'];
    _accountId = suggested is int ? suggested : null;
  }

  int? _column(String field) {
    final value = _mapping[field];
    if (field == 'purpose') {
      return value is List && value.isNotEmpty && value.first is int
          ? value.first as int
          : null;
    }
    return value is int ? value : null;
  }

  Future<void> _remap(String field, Object? value) async {
    setState(() {
      _busy = true;
      if (field == 'purpose') {
        _mapping['purpose'] = value == null ? <int>[] : [value];
      } else {
        _mapping[field] = value;
      }
    });
    final result = await widget.controller.request(
      'POST',
      '/api/v1/import/remap',
      body: {'token': _res['token'], 'mapping': _mapping},
    );
    if (!mounted) return;
    setState(() {
      _busy = false;
      if (result.data != null) {
        _res = result.data!;
        _mapping = Map<String, dynamic>.from(
          (result.data!['mapping'] as Map?) ?? _mapping,
        );
      }
    });
    if (result.error != null) _toast(context, result.error!);
  }

  Future<void> _commit() async {
    if (_accountId == null) {
      _toast(context, 'Bitte ein Konto wählen.');
      return;
    }
    setState(() => _busy = true);
    final result = await widget.controller.request(
      'POST',
      '/api/v1/import/commit',
      body: {
        'token': _res['token'],
        'mapping': _mapping,
        'account_id': _accountId,
      },
      reload: true,
    );
    if (!mounted) return;
    setState(() => _busy = false);
    if (result.data == null) {
      _toast(context, result.error ?? 'Der Import hat nicht geklappt.');
      return;
    }
    final added = result.data!['added'] ?? 0;
    final skipped = result.data!['skipped'] ?? 0;
    _toast(
      context,
      '$added Buchungen importiert'
      '${skipped is int && skipped > 0 ? ', $skipped waren schon da' : ''}',
    );
    Navigator.of(context).pop();
  }

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final klar = KlarColors.of(context);
    final headers = (_res['headers'] as List?)?.map(_text).toList() ?? [];
    final labels = (_res['field_labels'] as Map?) ?? const {};
    final fields = (_res['fields'] as List?)?.map(_text).toList() ?? const [];
    final preview = _list(_res['preview']);
    final count = _res['count'] is int ? _res['count'] as int : 0;
    final accounts = widget.controller.accounts
        .where((a) => a.type != 'taschengeld')
        .toList();
    return Scaffold(
      appBar: AppBar(title: const Text('Import prüfen')),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
        children: [
          if (_text(_res['error']).isNotEmpty)
            Text(
              _text(_res['error']),
              style: textTheme.bodyMedium?.copyWith(color: klar.warn),
            )
          else
            Text(
              '${_text(_res['format'])}: $count Buchungen',
              style: textTheme.titleMedium,
            ),
          if (_res['invert_suggested'] == true)
            Text(
              'Fast alle Beträge sind positiv. Bei Kreditkarten stehen '
              'Ausgaben oft ohne Minus – dann „Vorzeichen umkehren“ wählen.',
              style: textTheme.bodySmall?.copyWith(color: klar.warn),
            ),
          const SizedBox(height: 12),
          DropdownButtonFormField<int>(
            initialValue: _accountId,
            decoration: const InputDecoration(labelText: 'In welches Konto?'),
            items: [
              for (final a in accounts)
                DropdownMenuItem(value: a.id, child: Text(a.name)),
            ],
            onChanged: _busy ? null : (v) => setState(() => _accountId = v),
          ),
          if (headers.isNotEmpty) ...[
            const SizedBox(height: 18),
            const SectionTitle('Spaltenzuordnung'),
            for (final field in fields)
              DropdownButtonFormField<int?>(
                key: ValueKey('map-$field-${_column(field)}'),
                initialValue: _column(field),
                decoration: InputDecoration(
                  labelText: _text(labels[field]).isEmpty
                      ? field
                      : _text(labels[field]),
                ),
                items: [
                  const DropdownMenuItem<int?>(
                    value: null,
                    child: Text('nicht vorhanden'),
                  ),
                  for (var i = 0; i < headers.length; i++)
                    DropdownMenuItem<int?>(
                      value: i,
                      child: Text(
                        headers[i].isEmpty ? 'Spalte ${i + 1}' : headers[i],
                      ),
                    ),
                ],
                onChanged: _busy ? null : (v) => _remap(field, v),
              ),
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              title: const Text('Vorzeichen umkehren'),
              subtitle: const Text('Ausgaben stehen in der Datei ohne Minus'),
              value: _mapping['invert'] == true,
              onChanged: _busy ? null : (v) => _remap('invert', v),
            ),
          ],
          if (preview.isNotEmpty) ...[
            const SizedBox(height: 12),
            const SectionTitle('Neueste Buchungen in der Datei'),
            for (final r in preview)
              EntryRow(
                title: _text(r['counterparty']).isNotEmpty
                    ? _text(r['counterparty'])
                    : (_text(r['purpose']).isNotEmpty
                          ? _text(r['purpose'])
                          : '–'),
                detail: _text(r['booking_date']),
                amount: formatSignedEuro(
                  (r['amount_cents'] as int? ?? 0) / 100,
                ),
                positive: (r['amount_cents'] as int? ?? 0) > 0,
              ),
          ],
          const SizedBox(height: 12),
          Text(
            'Bereits vorhandene Buchungen werden erkannt und nicht doppelt '
            'übernommen.',
            style: textTheme.bodySmall,
          ),
          const SizedBox(height: 12),
          FilledButton(
            onPressed: _busy || count == 0 ? null : _commit,
            child: Text('$count Buchungen importieren'),
          ),
        ],
      ),
    );
  }
}

/// Eine neue Bank über Open Banking verbinden: Bank wählen, bei der Bank
/// freigeben, die Adresse der letzten Seite einfügen.
class BankConnectPage extends StatefulWidget {
  const BankConnectPage({required this.controller, this.openUrl, super.key});

  final MobileConnectionController controller;
  final Future<bool> Function(Uri url)? openUrl;

  @override
  State<BankConnectPage> createState() => _BankConnectPageState();
}

class _BankConnectPageState extends State<BankConnectPage> {
  final _search = TextEditingController();
  final _address = TextEditingController();
  List<Map<String, dynamic>>? _banks;
  String? _chosen;
  String? _error;
  bool _busy = false;
  bool _opened = false;

  @override
  void initState() {
    super.initState();
    _search.addListener(() => setState(() {}));
    _loadBanks();
  }

  @override
  void dispose() {
    _search.dispose();
    _address.dispose();
    super.dispose();
  }

  Future<void> _loadBanks() async {
    final result = await widget.controller.request(
      'GET',
      '/api/v1/banks/aspsps',
      query: {'country': 'DE'},
    );
    if (!mounted) return;
    setState(() {
      _banks = _list(result.data?['items']);
      _error = result.error;
    });
  }

  Future<void> _open(String name) async {
    setState(() {
      _busy = true;
      _chosen = name;
      _error = null;
    });
    final result = await widget.controller.request(
      'POST',
      '/api/v1/banks/connect',
      body: {'aspsp': name, 'country': 'DE'},
    );
    if (!mounted) return;
    var opened = false;
    final url = _text(result.data?['url']);
    if (url.isNotEmpty) {
      try {
        final open =
            widget.openUrl ??
            (Uri uri) => launchUrl(uri, mode: LaunchMode.externalApplication);
        opened = await open(Uri.parse(url));
      } on Object {
        opened = false;
      }
    }
    if (!mounted) return;
    setState(() {
      _busy = false;
      _opened = opened;
      _error =
          result.error ??
          (opened ? null : 'Die Seite der Bank ließ sich nicht öffnen.');
    });
  }

  Future<void> _paste() async {
    final data = await Clipboard.getData(Clipboard.kTextPlain);
    final text = data?.text?.trim() ?? '';
    if (text.isNotEmpty) setState(() => _address.text = text);
  }

  Future<void> _finish() async {
    final address = _address.text.trim();
    if (address.isEmpty) {
      setState(() => _error = 'Füge die Adresse der letzten Seite ein.');
      return;
    }
    setState(() => _busy = true);
    final result = await widget.controller.request(
      'POST',
      '/api/v1/banks/connect/complete',
      body: {'text': address},
      reload: true,
    );
    if (!mounted) return;
    if (result.data == null) {
      setState(() {
        _busy = false;
        _error = result.error;
      });
      return;
    }
    final accounts = _list(result.data!['accounts']).length;
    _toast(
      context,
      '${_text(result.data!['name'])} verbunden: $accounts Konten. Neue '
      'Umsätze kommen mit dem nächsten Abruf.',
    );
    Navigator.of(context).pop(true);
  }

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final klar = KlarColors.of(context);
    final query = _search.text.trim().toLowerCase();
    final banks = (_banks ?? const <Map<String, dynamic>>[])
        .where((b) => _text(b['name']).toLowerCase().contains(query))
        .take(40)
        .toList();
    return Scaffold(
      appBar: AppBar(title: const Text('Bank verbinden')),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
        children: [
          if (_error != null)
            Padding(
              padding: const EdgeInsets.only(bottom: 10),
              child: Text(_error!, style: TextStyle(color: klar.warn)),
            ),
          if (_chosen == null) ...[
            Text('1. Bank wählen', style: textTheme.titleMedium),
            TextField(
              controller: _search,
              decoration: const InputDecoration(
                labelText: 'Bank suchen',
                prefixIcon: Icon(Icons.search),
              ),
            ),
            if (_banks == null)
              const Padding(
                padding: EdgeInsets.all(24),
                child: Center(child: CircularProgressIndicator()),
              ),
            for (final b in banks)
              ListTile(
                contentPadding: EdgeInsets.zero,
                title: Text(_text(b['name'])),
                subtitle: b['beta'] == true ? const Text('Beta') : null,
                onTap: _busy ? null : () => _open(_text(b['name'])),
              ),
          ] else ...[
            Text(_chosen!, style: textTheme.titleLarge),
            const SizedBox(height: 12),
            Text('1. Bei der Bank freigeben', style: textTheme.titleMedium),
            Text(
              'Die Seite der Bank öffnet sich im Browser. Melde dich dort an '
              'und hake die Konten an.',
              style: textTheme.bodyMedium,
            ),
            OutlinedButton.icon(
              onPressed: _busy ? null : () => _open(_chosen!),
              icon: const Icon(Icons.open_in_new_rounded, size: 18),
              label: Text(_opened ? 'Noch einmal öffnen' : 'Bank öffnen'),
            ),
            const SizedBox(height: 18),
            Text('2. Adresse einfügen', style: textTheme.titleMedium),
            Text(
              'Nach der Freigabe landest du auf einer Seite von Enable '
              'Banking. Kopiere ihre Adresse und füge sie hier ein.',
              style: textTheme.bodyMedium,
            ),
            TextField(
              controller: _address,
              enabled: !_busy,
              keyboardType: TextInputType.url,
              autocorrect: false,
              minLines: 1,
              maxLines: 3,
              decoration: InputDecoration(
                labelText: 'Adresse der letzten Seite',
                suffixIcon: IconButton(
                  tooltip: 'Einfügen',
                  onPressed: _busy ? null : _paste,
                  icon: const Icon(Icons.content_paste_rounded),
                ),
              ),
            ),
            const SizedBox(height: 16),
            FilledButton(
              onPressed: _busy ? null : _finish,
              child: Text(_busy ? 'Einen Moment …' : 'Verbindung abschließen'),
            ),
            TextButton(
              onPressed: _busy ? null : () => setState(() => _chosen = null),
              child: const Text('Andere Bank wählen'),
            ),
          ],
        ],
      ),
    );
  }
}
