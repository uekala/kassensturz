import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/formatting.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/widgets/klar_widgets.dart';

const _path = '/api/v1/vorabpauschale';

const _exemptLabels = {
  30: 'Aktienfonds, 30 % steuerfrei',
  15: 'Mischfonds, 15 % steuerfrei',
  0: 'Sonstiger Fonds, nichts steuerfrei',
  60: 'Immobilienfonds, 60 % steuerfrei',
  80: 'Auslandsimmobilien, 80 % steuerfrei',
};

String _euro(Object? cents) => formatEuro((cents as int? ?? 0) / 100);

String _day(Object? iso) {
  final day = DateTime.parse('$iso');
  return '${day.day}.${day.month}.${day.year}';
}

/// 12.5 → „12,5“, 3.0 → „3“.
String _pieces(num value) {
  final text = value.toStringAsFixed(6).replaceFirst(RegExp(r'\.?0+$'), '');
  return text.replaceAll('.', ',');
}

List<Map<String, dynamic>> _maps(Object? raw) => [
  if (raw is List)
    for (final entry in raw.whereType<Map>()) Map<String, dynamic>.from(entry),
];

/// Vorabpauschale: Steuer auf Fonds, die die Bank Anfang Januar einzieht, geschätzt.
class VorabPage extends StatefulWidget {
  const VorabPage({required this.controller, super.key});

  final MobileConnectionController controller;

  @override
  State<VorabPage> createState() => _VorabPageState();
}

class _VorabPageState extends State<VorabPage> {
  Map<String, dynamic>? _data;
  String? _error;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _send('GET');
  }

  Future<void> _send(
    String method, {
    String path = '',
    Map<String, dynamic>? body,
  }) async {
    setState(() => _busy = true);
    final result = await widget.controller.request(
      method,
      '$_path$path',
      body: body,
    );
    if (!mounted) return;
    setState(() {
      _busy = false;
      _error = result.error;
      _data = result.data ?? _data;
    });
  }

  Future<void> _edit(Map<String, dynamic> item) async {
    final body = await showModalBottomSheet<Map<String, dynamic>>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (context) => Padding(
        padding: EdgeInsets.only(
          bottom: MediaQuery.viewInsetsOf(context).bottom,
        ),
        child: _FundSheet(data: _data!, item: item),
      ),
    );
    if (body != null && mounted) {
      await _send('PUT', path: '/position', body: body);
    }
  }

  static String _groupText(Map<String, dynamic> group) {
    if (group['booked_cents'] != null) {
      return '${_euro(group['booked_cents'])} sind schon abgebucht';
    }
    return [
      'Steuerpflichtig ${_euro(group['taxable_cents'])}',
      if (group['has_order'] == true)
        '${_euro(group['covered_cents'])} deckt der Freistellungsauftrag'
      else
        'Kein Freistellungsauftrag eingetragen',
      if ((group['tax_cents'] as int? ?? 0) > 0)
        group['payer'] == null
            ? 'Kein Konto dieser Bank gefunden'
            : 'Von ${group['payer']}',
    ].join('\n');
  }

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    final data = _data;
    final items = _maps(data?['items']);
    final tax = data?['tax_cents'] as int? ?? 0;
    return Scaffold(
      appBar: AppBar(title: const Text('Vorabpauschale')),
      body: SafeArea(
        child: data == null
            ? Center(
                child: _error == null
                    ? const CircularProgressIndicator()
                    : Padding(
                        padding: const EdgeInsets.all(24),
                        child: Text(_error!, textAlign: TextAlign.center),
                      ),
              )
            : RefreshIndicator(
                onRefresh: () => _send('GET'),
                child: ListView(
                  physics: const AlwaysScrollableScrollPhysics(),
                  padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
                  children: [
                    if (items.isEmpty)
                      const QuietMessage(
                        'Keine Fonds oder ETFs mit Positionen gefunden.',
                      )
                    else ...[
                      Text(_euro(tax), style: textTheme.headlineMedium),
                      const SizedBox(height: 4),
                      Text(
                        tax > 0
                            ? 'Steuer auf deine Fonds für ${data['year']}, '
                                  'voraussichtlich ab ${_day(data['due'])}'
                            : 'Für ${data['year']} fällt voraussichtlich '
                                  'keine Steuer an.',
                        style: textTheme.bodyMedium,
                      ),
                      const SizedBox(height: 18),
                      for (final group in _maps(data['groups'])) ...[
                        Text(
                          '${group['bank']}: '
                          '${_euro(group['booked_cents'] ?? group['tax_cents'])}',
                          style: textTheme.titleMedium,
                        ),
                        Text(_groupText(group), style: textTheme.bodyMedium),
                        const SizedBox(height: 14),
                      ],
                      Text('Fonds', style: textTheme.titleLarge),
                      const SizedBox(height: 8),
                      for (final item in items) ...[
                        LinkTile(
                          icon: Icons.pie_chart_outline_rounded,
                          title: '${item['name']}',
                          subtitle:
                              item['error'] as String? ??
                              '${_euro(item['vorab_cents'])} Vorabpauschale\n'
                                  '${item['account']}, '
                                  '${item['exempt_percent']} % steuerfrei',
                          onTap: () => _edit(item),
                        ),
                        const SizedBox(height: 10),
                      ],
                      DropdownButtonFormField<int>(
                        initialValue: data['church'] as int? ?? 0,
                        decoration: const InputDecoration(
                          labelText: 'Kirchensteuer',
                        ),
                        items: const [
                          DropdownMenuItem(value: 0, child: Text('Keine')),
                          DropdownMenuItem(value: 8, child: Text('8 %')),
                          DropdownMenuItem(value: 9, child: Text('9 %')),
                        ],
                        onChanged: _busy
                            ? null
                            : (value) => _send(
                                'PUT',
                                path: '/church',
                                body: {'church': value},
                              ),
                      ),
                      const SizedBox(height: 12),
                      OutlinedButton(
                        onPressed: _busy
                            ? null
                            : () => _send('POST', path: '/refresh'),
                        child: const Text('Kurse des Jahres abrufen'),
                      ),
                    ],
                    if (_error != null)
                      Padding(
                        padding: const EdgeInsets.only(top: 8),
                        child: Text(
                          _error!,
                          style: TextStyle(color: klar.warn),
                        ),
                      ),
                    const SizedBox(height: 12),
                    Text(
                      '${data['upper_limit'] == true ? 'Hast du ${data['year']} Anteile dazugekauft, trag beim Fonds die '
                                'Stückzahl vom Jahresanfang ein. Sonst ist die Schätzung zu hoch. ' : ''}'
                      'Genau rechnet deine Bank. Der Betrag steht auch in der '
                      'Prognose.',
                      style: textTheme.bodySmall,
                    ),
                  ],
                ),
              ),
      ),
    );
  }
}

class _FundSheet extends StatefulWidget {
  const _FundSheet({required this.data, required this.item});

  final Map<String, dynamic> data;
  final Map<String, dynamic> item;

  @override
  State<_FundSheet> createState() => _FundSheetState();
}

class _FundSheetState extends State<_FundSheet> {
  late int _exempt = widget.item['exempt_percent'] as int;
  late final _start = TextEditingController(
    text: switch (widget.item['start_quantity']) {
      final num value => _pieces(value),
      _ => '',
    },
  );
  String? _error;

  @override
  void dispose() {
    _start.dispose();
    super.dispose();
  }

  void _save() {
    final text = _start.text.trim().replaceAll('.', '').replaceAll(',', '.');
    final start = double.tryParse(text);
    if (text.isNotEmpty && (start == null || start < 0)) {
      setState(() => _error = 'Bitte gib eine Stückzahl ein.');
      return;
    }
    Navigator.of(context).pop({
      'key': widget.item['key'],
      'exempt_percent': _exempt,
      'start_quantity': start,
    });
  }

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final item = widget.item;
    return SafeArea(
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text('${item['name']}', style: textTheme.titleLarge),
            const SizedBox(height: 4),
            Text(
              '${_pieces(item['quantity'] as num)} Anteile, heute '
              '${_euro(item['value_cents'])}',
              style: textTheme.bodySmall,
            ),
            const SizedBox(height: 12),
            DropdownButtonFormField<int>(
              initialValue: _exempt,
              isExpanded: true,
              decoration: const InputDecoration(labelText: 'Art des Fonds'),
              items: [
                for (final choice
                    in (widget.data['exempt_choices'] as List).whereType<int>())
                  DropdownMenuItem(
                    value: choice,
                    child: Text(_exemptLabels[choice] ?? '$choice %'),
                  ),
              ],
              onChanged: (value) => setState(() => _exempt = value ?? _exempt),
            ),
            if (item['basis'] != 'trades') ...[
              const SizedBox(height: 12),
              TextField(
                controller: _start,
                keyboardType: const TextInputType.numberWithOptions(
                  decimal: true,
                ),
                decoration: InputDecoration(
                  labelText: 'Anteile am 1. Januar ${widget.data['year']}',
                  hintText: 'alle',
                  errorText: _error,
                ),
              ),
              const SizedBox(height: 4),
              Text(
                'Leer heißt: alle waren schon da. Den Rest rechnet Kassensturz '
                'als gleichmäßig über das Jahr gekauft.',
                style: textTheme.bodySmall,
              ),
            ],
            const SizedBox(height: 16),
            FilledButton(onPressed: _save, child: const Text('Speichern')),
          ],
        ),
      ),
    );
  }
}
