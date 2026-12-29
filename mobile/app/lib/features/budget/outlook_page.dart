import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/formatting.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/networking/mobile_models.dart';
import '../../core/widgets/klar_widgets.dart';

const _path = '/api/v1/outlook';

const _types = {
  'once': 'Einmalige Zahlung',
  'monthly': 'Monatliche Zahlung',
  'contract': 'Vertrag oder Einkommen ändern',
  'everyday': 'Ausgaben im Alltag',
};

const _months = [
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

int _cents(Object? value) => (value as num? ?? 0).toInt();
String _euro(Object? cents) => formatEuro(_cents(cents) / 100);
String _signed(Object? cents) => formatSignedEuro(_cents(cents) / 100);
String _day(Object? iso) => formatDate(DateTime.parse('$iso'));

/// „2027-03“ oder „2027-03-15“ → „März 2027“.
String _month(Object? iso) {
  final parts = '$iso'.split('-');
  return '${_months[int.parse(parts[1]) - 1]} ${parts[0]}';
}

List<Map<String, dynamic>> _maps(Object? raw) => [
  if (raw is List)
    for (final entry in raw.whereType<Map>()) Map<String, dynamic>.from(entry),
];

/// Kontostand der nächsten zwölf Monate, dazu „Was wäre, wenn“.
class OutlookPage extends StatefulWidget {
  const OutlookPage({required this.controller, super.key});

  final MobileConnectionController controller;

  @override
  State<OutlookPage> createState() => _OutlookPageState();
}

class _OutlookPageState extends State<OutlookPage> {
  Map<String, dynamic>? _data;
  String? _error;
  bool _busy = false;

  List<Map<String, dynamic>> get _changes => _maps(_data?['changes']);

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final result = await widget.controller.request('GET', _path);
    if (!mounted) return;
    setState(() {
      _error = result.error;
      _data = result.data ?? _data;
    });
  }

  Future<void> _save(List<Map<String, dynamic>> changes) async {
    setState(() => _busy = true);
    final result = await widget.controller.request(
      'PUT',
      '$_path/changes',
      body: {
        // Den Namen des Vertrags ergänzt der Server nur für die Anzeige.
        'changes': [
          for (final change in changes) {...change}..remove('name'),
        ],
      },
    );
    if (!mounted) return;
    setState(() {
      _busy = false;
      _error = result.error;
      _data = result.data ?? _data;
    });
  }

  Future<void> _edit([int? index]) async {
    final changes = _changes;
    final result = await showModalBottomSheet<_Edited>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (context) => Padding(
        padding: EdgeInsets.only(
          bottom: MediaQuery.viewInsetsOf(context).bottom,
        ),
        child: _ChangeSheet(
          contracts: _maps(_data?['contracts']),
          change: index == null ? null : changes[index],
        ),
      ),
    );
    if (result == null || !mounted) return;
    if (index != null) changes.removeAt(index);
    if (result.change case final change?) {
      changes.insert(index ?? changes.length, change);
    }
    await _save(changes);
  }

  static (String, String) _changeText(Map<String, dynamic> change) {
    final cents = _cents(change['cents']);
    final from = _day(change['date']);
    return switch (change['type']) {
      'once' => ('${change['label']}', '$from, ${_signed(cents)}'),
      'monthly' => (
        '${change['label']}',
        '${_signed(cents)} im Monat ab $from'
            '${change['until'] == null ? '' : ' bis ${_day(change['until'])}'}',
      ),
      'contract' => (
        '${change['name']}',
        cents == 0 ? 'endet am $from' : 'ab $from ${_euro(cents.abs())}',
      ),
      _ => ('Alltag', 'ab $from ${_euro(cents)} im Monat'),
    };
  }

  @override
  Widget build(BuildContext context) {
    final data = _data;
    return Scaffold(
      appBar: AppBar(title: const Text('Zwölf Monate voraus')),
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
                onRefresh: _load,
                child: ListView(
                  physics: const AlwaysScrollableScrollPhysics(),
                  padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
                  children: _content(context, data),
                ),
              ),
      ),
    );
  }

  List<Widget> _content(BuildContext context, Map<String, dynamic> data) {
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    final base = Map<String, dynamic>.from(data['base'] as Map);
    final changed = data['changed'] is Map
        ? Map<String, dynamic>.from(data['changed'] as Map)
        : null;
    final shown = changed ?? base;
    final low = shown['low'] as Map;
    final difference = _cents(shown['end_cents']) - _cents(base['end_cents']);
    final changes = _changes;
    return [
      AmountHeadline(
        label: 'Ende ${_month(data['until'])}',
        amount: _euro(shown['end_cents']),
        note:
            'Am wenigsten: ${_euro(low['cents'])} am ${_day(low['date'])}'
            '${changed == null ? '' : '\n${_signed(difference)} durch deine Änderungen'}',
        size: 36,
      ),
      const SizedBox(height: 14),
      Semantics(
        label: 'Verlauf des Kontostands bis ${_day(data['until'])}',
        child: SizedBox(
          height: 150,
          child: CustomPaint(
            size: Size.infinite,
            painter: _OutlookPainter(
              base: _curve(base),
              changed: changed == null ? null : _curve(changed),
              line: klar.accent,
              guide: klar.border,
              zero: klar.warn,
            ),
          ),
        ),
      ),
      const SizedBox(height: 6),
      Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Text('Heute', style: textTheme.bodySmall),
          Text(_month(data['until']), style: textTheme.bodySmall),
        ],
      ),
      if (changed != null)
        Text('Gestrichelt: ohne Änderungen', style: textTheme.bodySmall),
      const SizedBox(height: 22),
      Text('Was wäre, wenn', style: textTheme.titleLarge),
      const SizedBox(height: 4),
      if (changes.isEmpty)
        Text(
          'Probier aus, was ein neuer Vertrag, ein höheres Gehalt oder eine '
          'große Anschaffung ausmacht. Das ändert nichts an deinen Daten.',
          style: textTheme.bodyMedium,
        ),
      for (final (index, change) in changes.indexed)
        ListTile(
          contentPadding: EdgeInsets.zero,
          title: Text(_changeText(change).$1),
          subtitle: Text(_changeText(change).$2),
          onTap: _busy ? null : () => _edit(index),
          trailing: Switch(
            value: change['on'] == true,
            onChanged: _busy
                ? null
                : (value) {
                    changes[index] = {...change, 'on': value};
                    _save(changes);
                  },
          ),
        ),
      const SizedBox(height: 8),
      OutlinedButton.icon(
        onPressed: _busy ? null : _edit,
        icon: const Icon(Icons.add_rounded),
        label: const Text('Änderung hinzufügen'),
      ),
      if (_error != null)
        Padding(
          padding: const EdgeInsets.only(top: 8),
          child: Text(_error!, style: TextStyle(color: klar.warn)),
        ),
      const SizedBox(height: 22),
      Text('Monat für Monat', style: textTheme.titleLarge),
      const SizedBox(height: 8),
      for (final month in _maps(shown['months']))
        Padding(
          padding: const EdgeInsets.symmetric(vertical: 8),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Text(
                      _month(month['month']),
                      style: textTheme.titleMedium,
                    ),
                  ),
                  Text(
                    _euro(month['end_cents']),
                    style: textTheme.titleMedium?.copyWith(
                      color: _cents(month['end_cents']) < 0 ? klar.warn : null,
                    ),
                  ),
                ],
              ),
              Text(
                [
                  'Rein ${_euro(month['in_cents'])}, '
                      'fest raus ${_euro(month['fixed_cents'])}, '
                      'Alltag ${_euro(month['everyday_cents'])}',
                  for (final event in _maps(month['events']))
                    '${_day(event['date'])} ${event['name']}: '
                        '${_signed(event['cents'])}',
                ].join('\n'),
                style: textTheme.bodySmall,
              ),
            ],
          ),
        ),
      const SizedBox(height: 12),
      for (final loan in _maps(data['loans']))
        Padding(
          padding: const EdgeInsets.only(bottom: 8),
          child: Text(
            '${loan['name']} ist im ${_month(loan['date'])} abbezahlt, danach '
            'bleiben ${_euro(loan['cents'])} im Monat mehr.',
            style: textTheme.bodyMedium,
          ),
        ),
      Text(
        'Eine Schätzung aus Verträgen, Einkommen, Raten und '
        '${_euro(data['everyday_month_cents'])} für den Alltag im Monat. Rechts '
        'steht der Stand am Monatsende.',
        style: textTheme.bodySmall,
      ),
    ];
  }

  static List<double> _curve(Map<String, dynamic> line) => [
    for (final value in line['curve'] as List) (value as num).toDouble(),
  ];
}

/// Ergebnis des Blatts: die Änderung, oder null, wenn sie entfernt werden soll.
class _Edited {
  const _Edited(this.change);

  final Map<String, dynamic>? change;
}

class _ChangeSheet extends StatefulWidget {
  const _ChangeSheet({required this.contracts, this.change});

  final List<Map<String, dynamic>> contracts;
  final Map<String, dynamic>? change;

  @override
  State<_ChangeSheet> createState() => _ChangeSheetState();
}

class _ChangeSheetState extends State<_ChangeSheet> {
  late String _type = widget.change?['type'] as String? ?? 'once';
  late String? _key =
      widget.contracts.any((c) => c['key'] == widget.change?['key'])
      ? widget.change!['key'] as String
      : widget.contracts.firstOrNull?['key'] as String?;
  late bool _income = _cents(widget.change?['cents']) > 0;
  late DateTime _date = widget.change == null
      ? DateUtils.dateOnly(DateTime.now())
      : DateTime.parse('${widget.change!['date']}');
  late DateTime? _until = switch (widget.change?['until']) {
    final String value => DateTime.parse(value),
    _ => null,
  };
  late final _label = TextEditingController(
    text: widget.change?['label'] as String? ?? '',
  );
  late final _amount = TextEditingController(
    text: widget.change == null
        ? ''
        : (_cents(widget.change!['cents']).abs() / 100)
              .toStringAsFixed(2)
              .replaceAll('.', ','),
  );
  String? _error;

  bool get _named => _type == 'once' || _type == 'monthly';

  @override
  void dispose() {
    _label.dispose();
    _amount.dispose();
    super.dispose();
  }

  Future<void> _pick({required bool until}) async {
    final today = DateUtils.dateOnly(DateTime.now());
    final current = until ? _until ?? _date : _date;
    final picked = await showDatePicker(
      context: context,
      initialDate: current,
      firstDate: current.isBefore(today) ? current : today,
      lastDate: DateTime(today.year + 30, 12, 31),
    );
    if (picked == null || !mounted) return;
    setState(() => until ? _until = picked : _date = picked);
  }

  void _save() {
    final text = _amount.text.trim();
    final zero = RegExp(r'^0+([.,]0{1,2})?$').hasMatch(text);
    var cents = zero ? 0 : parseAmountToCents(text);
    if (cents == null || (cents == 0 && _named)) {
      setState(() => _error = 'Bitte gib einen Betrag ein.');
      return;
    }
    final label = _label.text.trim();
    if (_named && label.isEmpty) {
      setState(() => _error = 'Bitte gib eine Bezeichnung ein.');
      return;
    }
    final contract = widget.contracts
        .where((entry) => entry['key'] == _key)
        .firstOrNull;
    if (_type == 'contract' && contract == null) {
      setState(() => _error = 'Es gibt noch keinen Vertrag.');
      return;
    }
    final negative = _named
        ? !_income
        : _type == 'contract' && _cents(contract!['amount_cents']) < 0;
    if (negative) cents = -cents;
    Navigator.of(context).pop(
      _Edited({
        'type': _type,
        'on': widget.change?['on'] ?? true,
        'date': formatIsoDate(_date),
        'cents': cents,
        if (_named) 'label': label,
        if (_type == 'monthly')
          'until': _until == null ? null : formatIsoDate(_until!),
        if (_type == 'contract') 'key': _key,
      }),
    );
  }

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    return SafeArea(
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          mainAxisSize: MainAxisSize.min,
          children: [
            DropdownButtonFormField<String>(
              initialValue: _type,
              isExpanded: true,
              decoration: const InputDecoration(labelText: 'Was ändert sich?'),
              items: [
                for (final entry in _types.entries)
                  DropdownMenuItem(value: entry.key, child: Text(entry.value)),
              ],
              onChanged: (value) => setState(() => _type = value ?? _type),
            ),
            const SizedBox(height: 12),
            if (_type == 'contract') ...[
              DropdownButtonFormField<String>(
                initialValue: _key,
                isExpanded: true,
                decoration: const InputDecoration(
                  labelText: 'Vertrag oder Einkommen',
                ),
                items: [
                  for (final contract in widget.contracts)
                    DropdownMenuItem(
                      value: '${contract['key']}',
                      child: Text(
                        '${contract['name']}, '
                        '${_euro(_cents(contract['amount_cents']).abs())} '
                        '${contract['interval']}',
                        overflow: TextOverflow.ellipsis,
                      ),
                    ),
                ],
                onChanged: (value) => setState(() => _key = value ?? _key),
              ),
              const SizedBox(height: 12),
            ],
            if (_named) ...[
              TextField(
                key: const ValueKey('outlook-label'),
                controller: _label,
                maxLength: 60,
                textCapitalization: TextCapitalization.sentences,
                decoration: const InputDecoration(
                  labelText: 'Bezeichnung',
                  counterText: '',
                ),
              ),
              const SizedBox(height: 12),
              SegmentedButton<bool>(
                segments: const [
                  ButtonSegment(value: false, label: Text('Ausgabe')),
                  ButtonSegment(value: true, label: Text('Einnahme')),
                ],
                selected: {_income},
                onSelectionChanged: (value) =>
                    setState(() => _income = value.first),
              ),
              const SizedBox(height: 12),
            ],
            TextField(
              key: const ValueKey('outlook-amount'),
              controller: _amount,
              keyboardType: const TextInputType.numberWithOptions(
                decimal: true,
              ),
              decoration: InputDecoration(
                labelText: switch (_type) {
                  'monthly' => 'Betrag im Monat',
                  'contract' => 'Neuer Betrag (0, wenn er endet)',
                  'everyday' => 'Alltag im Monat',
                  _ => 'Betrag',
                },
                suffixText: '€',
              ),
            ),
            const SizedBox(height: 12),
            OutlinedButton(
              onPressed: () => _pick(until: false),
              child: Text(
                '${_type == 'once' ? 'Am' : 'Ab'} ${formatDate(_date)}',
              ),
            ),
            if (_type == 'monthly')
              Row(
                children: [
                  Expanded(
                    child: TextButton(
                      onPressed: () => _pick(until: true),
                      child: Text(
                        _until == null
                            ? 'Ohne Ende'
                            : 'Bis ${formatDate(_until!)}',
                      ),
                    ),
                  ),
                  if (_until != null)
                    IconButton(
                      tooltip: 'Ende entfernen',
                      onPressed: () => setState(() => _until = null),
                      icon: const Icon(Icons.close_rounded),
                    ),
                ],
              ),
            if (_error != null)
              Padding(
                padding: const EdgeInsets.only(top: 8),
                child: Text(_error!, style: TextStyle(color: klar.warn)),
              ),
            const SizedBox(height: 12),
            FilledButton(onPressed: _save, child: const Text('Übernehmen')),
            if (widget.change != null)
              TextButton(
                onPressed: () => Navigator.of(context).pop(const _Edited(null)),
                child: const Text('Entfernen'),
              ),
          ],
        ),
      ),
    );
  }
}

class _OutlookPainter extends CustomPainter {
  _OutlookPainter({
    required this.base,
    required this.changed,
    required this.line,
    required this.guide,
    required this.zero,
  });

  final List<double> base;
  final List<double>? changed;
  final Color line;
  final Color guide;
  final Color zero;

  @override
  void paint(Canvas canvas, Size size) {
    if (base.length < 2) return;
    final all = [...base, ...?changed];
    final low = math.min(0.0, all.reduce(math.min));
    final high = math.max(low + 100, all.reduce(math.max));
    double y(double value) =>
        4 + (1 - (value - low) / (high - low)) * (size.height - 8);
    Path path(List<double> values) {
      final step = size.width / (values.length - 1);
      final path = Path()..moveTo(0, y(values.first));
      for (var index = 1; index < values.length; index++) {
        path.lineTo(index * step, y(values[index]));
      }
      return path;
    }

    canvas.drawLine(
      Offset(0, y(0)),
      Offset(size.width, y(0)),
      Paint()
        ..color = low < 0 ? zero : guide
        ..strokeWidth = 1,
    );
    final stroke = Paint()
      ..color = line
      ..style = PaintingStyle.stroke
      ..strokeWidth = 2.2
      ..strokeJoin = StrokeJoin.round;
    if (changed case final values?) {
      canvas.drawPath(path(values), stroke);
      for (final metric in path(base).computeMetrics()) {
        for (var at = 0.0; at < metric.length; at += 9) {
          canvas.drawPath(metric.extractPath(at, at + 5), stroke);
        }
      }
    } else {
      canvas.drawPath(path(base), stroke);
    }
  }

  @override
  bool shouldRepaint(_OutlookPainter old) =>
      old.base != base || old.changed != changed || old.line != line;
}
