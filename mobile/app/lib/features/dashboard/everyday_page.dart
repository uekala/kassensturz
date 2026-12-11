import 'package:material_ui/material_ui.dart';

import '../../core/formatting.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/networking/mobile_models.dart';
import '../../core/privacy.dart';
import '../../core/widgets/klar_widgets.dart';

int _int(dynamic value) => value is int ? value : 0;
String _text(dynamic value) => value == null ? '' : value.toString();
List<Map<String, dynamic>> _list(dynamic value) => value is List
    ? value.whereType<Map>().map(Map<String, dynamic>.from).toList()
    : const [];
String _round(int cents) => formatEuro((cents / 100).roundToDouble());

const _monthNames = [
  'Januar',
  'Februar',
  'März',
  'April',
  'Mai',
  'Juni',
  'Juli',
  'August',
  'September',
  'Oktober',
  'November',
  'Dezember',
];

String _month(String value) {
  final parts = value.split('-');
  final m = parts.length == 2 ? int.tryParse(parts[1]) : null;
  if (m == null || m < 1 || m > 12) return value;
  return '${_monthNames[m - 1]} ${parts[0]}';
}

/// „Dein Alltag in der Prognose“ wie im Web: Monate, Kategorien, Empfänger, und
/// Empfänger herausnehmen, die nicht zum Alltag gehören.
class EverydayPage extends StatefulWidget {
  const EverydayPage({required this.controller, super.key});

  final MobileConnectionController controller;

  @override
  State<EverydayPage> createState() => _EverydayPageState();
}

class _EverydayPageState extends State<EverydayPage> {
  Map<String, dynamic>? _data;
  String? _error;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final result = await widget.controller.request(
      'GET',
      '/api/v1/forecast/everyday',
    );
    if (!mounted) return;
    setState(() {
      _error = result.error;
      _data = result.data ?? _data;
    });
  }

  Future<void> _change(String name, bool excluded) async {
    setState(() => _busy = true);
    final result = await widget.controller.request(
      'POST',
      '/api/v1/forecast/everyday/payee',
      body: {'name': name, 'excluded': excluded},
      reload: true,
    );
    if (!mounted) return;
    setState(() {
      _busy = false;
      if (result.data != null) _data = result.data;
    });
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(
          result.error ??
              (excluded
                  ? '$name zählt nicht mehr im Alltag'
                  : '$name zählt wieder mit'),
        ),
      ),
    );
  }

  /// Alltag im Monat selbst festlegen; `null` heißt wieder automatisch.
  Future<void> _setFixed(int? cents) async {
    setState(() => _busy = true);
    final result = await widget.controller.request(
      'POST',
      '/api/v1/forecast/everyday/fixed',
      body: {'cents': cents},
      reload: true,
    );
    if (!mounted) return;
    setState(() {
      _busy = false;
      if (result.data != null) _data = result.data;
    });
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(
          result.error ??
              (cents == null
                  ? 'Der Alltag wird wieder automatisch gerechnet'
                  : cents == 0
                  ? 'Alltag aus: Die Prognose rechnet nur mit Festem'
                  : 'Die Prognose rechnet mit ${_round(cents)} im Monat'),
        ),
      ),
    );
  }

  Future<void> _askFixed(int? current) async {
    final field = TextEditingController(
      text: current == null ? '' : (current / 100).round().toString(),
    );
    final cents = await showDialog<int>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('Alltag im Monat'),
        content: TextField(
          controller: field,
          autofocus: true,
          keyboardType: const TextInputType.numberWithOptions(decimal: true),
          decoration: const InputDecoration(
            labelText: 'Betrag',
            helperText: 'Einkäufe, Tanken, Freizeit – ohne Verträge.',
            suffixText: '€',
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(dialogContext),
            child: const Text('Abbrechen'),
          ),
          FilledButton(
            onPressed: () {
              final value = parseAmountToCents(field.text.trim());
              if (value != null && value >= 0) {
                Navigator.pop(dialogContext, value);
              }
            },
            child: const Text('Festlegen'),
          ),
        ],
      ),
    );
    field.dispose();
    if (cents != null) await _setFixed(cents);
  }

  @override
  Widget build(BuildContext context) {
    final data = _data;
    final textTheme = Theme.of(context).textTheme;
    return Scaffold(
      appBar: AppBar(title: const Text('Alltag in der Prognose')),
      body: RefreshIndicator(
        onRefresh: _load,
        child: ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
          children: data == null
              ? [
                  if (_error == null)
                    const Center(child: CircularProgressIndicator())
                  else
                    QuietMessage(_error!),
                ]
              : [
                  AmountHeadline(
                    label: 'Rund im Monat',
                    amount: PrivacyMode.mask(_round(_int(data['month_cents']))),
                    note: data['fixed_cents'] == 0
                        ? 'Alltag aus. Die Prognose rechnet nur mit Einkommen, '
                              'Verträgen und Geplantem.'
                        : data['fixed_cents'] is int
                        ? 'Von dir festgelegt. Damit rechnet die Prognose.'
                        : 'Alle Ausgaben der Konten in der Prognose, ohne '
                              'Verträge, Umbuchungen und große Einzelausgaben.',
                    size: 40,
                  ),
                  if (_text(data['explain']).isNotEmpty) ...[
                    const SizedBox(height: 8),
                    Text(_text(data['explain']), style: textTheme.bodySmall),
                  ],
                  // Ältere Server kennen keinen festen Betrag und schicken das
                  // Feld nicht mit.
                  if (data.containsKey('fixed_cents')) ...[
                    const SizedBox(height: 12),
                    Wrap(
                      spacing: 8,
                      runSpacing: 8,
                      children: [
                        OutlinedButton(
                          onPressed: _busy
                              ? null
                              : () => _askFixed(
                                  data['fixed_cents'] is int
                                      ? data['fixed_cents'] as int
                                      : null,
                                ),
                          child: Text(
                            _int(data['fixed_cents']) > 0
                                ? 'Betrag ändern'
                                : 'Betrag selbst festlegen',
                          ),
                        ),
                        if (data['fixed_cents'] != 0)
                          OutlinedButton(
                            onPressed: _busy ? null : () => _setFixed(0),
                            child: const Text('Alltag aus'),
                          ),
                        if (data['fixed_cents'] is int)
                          TextButton(
                            onPressed: _busy ? null : () => _setFixed(null),
                            child: const Text('Wieder automatisch'),
                          ),
                      ],
                    ),
                  ],
                  if (_list(data['months']).isNotEmpty) ...[
                    const SizedBox(height: 20),
                    const SectionTitle('Volle Monate'),
                    for (final m in _list(data['months']))
                      _Line(
                        _month(_text(m['month'])),
                        formatEuro(-_int(m['cents']) / 100),
                      ),
                  ],
                  if (_list(data['categories']).isNotEmpty) ...[
                    const SizedBox(height: 20),
                    SectionTitle(
                      data['basis'] == 'months'
                          ? 'Wofür, im üblichen Monat'
                          : 'Wofür, im Schnitt pro Monat',
                    ),
                    for (final c in _list(data['categories']))
                      _Line(
                        _text(c['name']),
                        formatEuro(-_int(c['month_cents']) / 100),
                      ),
                  ],
                  if (_list(data['payees']).isNotEmpty) ...[
                    const SizedBox(height: 20),
                    const SectionTitle('An wen am meisten'),
                    Text(
                      'Gehört ein Empfänger nicht zum Alltag, etwa eine '
                      'Geldanlage oder Geld an die Familie, nimm ihn heraus. Er '
                      'zählt weiter im Kontostand und in den Budgets.',
                      style: textTheme.bodySmall,
                    ),
                    for (final p in _list(data['payees']))
                      ListTile(
                        contentPadding: EdgeInsets.zero,
                        title: Text(_text(p['name'])),
                        subtitle: Text(
                          '${_int(p['count']) == 1 ? 'eine Buchung' : '${_int(p['count'])} Buchungen'}, '
                          '${_round(_int(p['month_cents']))} im Monat',
                        ),
                        trailing: p['can_exclude'] == true
                            ? TextButton(
                                onPressed: _busy
                                    ? null
                                    : () => _change(_text(p['name']), true),
                                child: const Text('Herausnehmen'),
                              )
                            : null,
                      ),
                  ],
                  if (_list(data['excluded']).isNotEmpty) ...[
                    const SizedBox(height: 20),
                    const SectionTitle('Nicht mitgezählt'),
                    for (final p in _list(data['excluded']))
                      ListTile(
                        contentPadding: EdgeInsets.zero,
                        title: Text(_text(p['name'])),
                        subtitle: const Text('von dir herausgenommen'),
                        trailing: TextButton(
                          onPressed: _busy
                              ? null
                              : () => _change(_text(p['name']), false),
                          child: const Text('Wieder mitzählen'),
                        ),
                      ),
                  ],
                ],
        ),
      ),
    );
  }
}

class _Line extends StatelessWidget {
  const _Line(this.title, this.value);

  final String title;
  final String value;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 6),
    child: Row(
      children: [
        Expanded(child: Text(title)),
        Text(PrivacyMode.mask(value)),
      ],
    ),
  );
}

/// Offene Ladevorgänge einer Abbuchung zuordnen, wie im Web unter „Laden“.
class ChargingLinkPage extends StatefulWidget {
  const ChargingLinkPage({required this.controller, super.key});

  final MobileConnectionController controller;

  @override
  State<ChargingLinkPage> createState() => _ChargingLinkPageState();
}

class _ChargingLinkPageState extends State<ChargingLinkPage> {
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
      '/api/v1/charging/unlinked',
    );
    if (!mounted) return;
    setState(() {
      _error = result.error;
      _items = result.data == null ? _items : _list(result.data!['items']);
    });
  }

  Future<void> _pick(Map<String, dynamic> session) async {
    final id = _int(session['id']);
    final result = await widget.controller.request(
      'GET',
      '/api/v1/charging/$id/suggestions',
    );
    if (!mounted) return;
    final options = _list(result.data?['items']);
    final chosen = await showModalBottomSheet<int>(
      context: context,
      showDragHandle: true,
      builder: (context) => SafeArea(
        child: ListView(
          shrinkWrap: true,
          children: [
            ListTile(
              title: const Text('Welche Abbuchung war es?'),
              subtitle: Text(
                result.error ??
                    (options.isEmpty
                        ? 'Keine passende Buchung in ±40 Tagen.'
                        : formatEuro(_int(session['total_cents']) / 100)),
              ),
            ),
            for (final o in options)
              ListTile(
                title: Text(_text(o['counterparty'])),
                subtitle: Text(
                  '${formatShortDate(_text(o['booking_date']))} · '
                  '${_text(o['account_name'])}',
                ),
                trailing: Text(formatEuro(_int(o['amount_cents']) / 100)),
                onTap: () => Navigator.of(context).pop(_int(o['id'])),
              ),
          ],
        ),
      ),
    );
    if (chosen == null || !mounted) return;
    final linked = await widget.controller.request(
      'POST',
      '/api/v1/charging/$id/link',
      body: {'tx_id': chosen},
      reload: true,
    );
    if (!mounted) return;
    ScaffoldMessenger.of(
      context,
    ).showSnackBar(SnackBar(content: Text(linked.error ?? 'Zugeordnet')));
    await _load();
  }

  @override
  Widget build(BuildContext context) {
    final items = _items;
    return Scaffold(
      appBar: AppBar(title: const Text('Ladevorgänge zuordnen')),
      body: RefreshIndicator(
        onRefresh: _load,
        child: ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
          children: [
            if (items == null && _error == null)
              const Center(child: CircularProgressIndicator())
            else if (items == null || items.isEmpty)
              QuietMessage(_error ?? 'Alle Ladevorgänge sind zugeordnet.')
            else
              for (final s in items)
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  leading: const Icon(Icons.ev_station_rounded),
                  title: Text(
                    _text(s['site']).isEmpty ? 'Ladevorgang' : _text(s['site']),
                  ),
                  subtitle: Text(
                    '${formatShortDate(_text(s['started']).split('T').first)} · '
                    '${_text(s['kwh'])} kWh',
                  ),
                  trailing: Text(formatEuro(_int(s['total_cents']) / 100)),
                  onTap: () => _pick(s),
                ),
          ],
        ),
      ),
    );
  }
}
