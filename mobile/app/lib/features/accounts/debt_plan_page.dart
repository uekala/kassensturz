import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/formatting.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/networking/mobile_models.dart';
import '../../core/widgets/klar_widgets.dart';
import 'loans_page.dart';

const _path = '/api/v1/debt-plan';

const _strategies = {
  'rate': 'Höchster Zins zuerst',
  'small': 'Kleinste Schuld zuerst',
};

const _kinds = {
  'loan': 'Kredit',
  'overdraft': 'Dispo',
  'card': 'Kreditkarte',
  'paypal': 'PayPal',
};

int _cents(Object? value) => (value as num? ?? 0).toInt();
String _euro(Object? cents) => formatEuro(_cents(cents) / 100);

String _input(int cents) =>
    cents == 0 ? '' : (cents / 100).toStringAsFixed(2).replaceAll('.', ',');

/// Leeres Feld und 0 heißen 0; null heißt „ungültig“.
int? _parse(String text) {
  final value = text.trim();
  if (value.isEmpty || RegExp(r'^0+([.,]0{1,2})?$').hasMatch(value)) return 0;
  return parseAmountToCents(value);
}

List<Map<String, dynamic>> _maps(Object? raw) => [
  if (raw is List)
    for (final entry in raw.whereType<Map>()) Map<String, dynamic>.from(entry),
];

/// Kredite, Dispo, Kreditkarten und PayPal-Raten in einem gemeinsamen Plan.
class DebtPlanPage extends StatefulWidget {
  const DebtPlanPage({required this.controller, super.key});

  final MobileConnectionController controller;

  @override
  State<DebtPlanPage> createState() => _DebtPlanPageState();
}

class _DebtPlanPageState extends State<DebtPlanPage> {
  final _extra = TextEditingController();
  final _once = TextEditingController();
  String _strategy = 'rate';
  Map<String, dynamic>? _data;
  String? _error;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _extra.dispose();
    _once.dispose();
    super.dispose();
  }

  Future<void> _load() => _send('GET');

  Future<void> _send(String method, {Map<String, dynamic>? body}) async {
    setState(() => _busy = true);
    final result = await widget.controller.request(method, _path, body: body);
    if (!mounted) return;
    setState(() {
      _busy = false;
      _error = result.error;
      if (result.data case final data?) {
        _data = data;
        _strategy = data['strategy'] as String;
        _extra.text = _input(_cents(data['extra_cents']));
        _once.text = _input(_cents(data['once_cents']));
      }
    });
  }

  Future<void> _save([(String, Map<String, dynamic>)? changed]) async {
    final extra = _parse(_extra.text);
    final once = _parse(_once.text);
    if (extra == null || once == null) {
      setState(() => _error = 'Bitte gib einen Betrag ein.');
      return;
    }
    FocusManager.instance.primaryFocus?.unfocus();
    final items = <String, dynamic>{
      for (final debt in _maps(_data?['items']))
        if (debt['kind'] != 'paypal')
          '${debt['id']}': {
            'extra': debt['extra'],
            if (debt['kind'] != 'loan')
              'payment_cents': _cents(debt['payment_cents']),
            if (debt['kind'] == 'card' && debt['rate_milli'] != null)
              'rate_milli': debt['rate_milli'],
          },
    };
    if (changed != null) items[changed.$1] = changed.$2;
    await _send(
      'PUT',
      body: {
        'extra_cents': extra,
        'once_cents': once,
        'strategy': _strategy,
        'items': items,
      },
    );
  }

  Future<void> _edit(Map<String, dynamic> debt) async {
    final item = await showModalBottomSheet<Map<String, dynamic>>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (context) => Padding(
        padding: EdgeInsets.only(
          bottom: MediaQuery.viewInsetsOf(context).bottom,
        ),
        child: _DebtSheet(debt: debt),
      ),
    );
    if (item != null && mounted) await _save(('${debt['id']}', item));
  }

  static String _debtText(Map<String, dynamic> debt) {
    final missing = debt['missing'] as List? ?? const [];
    if (debt['paid_in_full'] == true) {
      return 'Kreditkarte, wird jeden Monat ganz bezahlt';
    }
    if (missing.isNotEmpty) return loanMissingText(missing);
    if (debt['kind'] == 'paypal') return 'PayPal, feste Raten';
    final payment = _cents(debt['payment_cents']);
    return [
      '${_kinds[debt['kind']]}, '
          '${formatPercentMilli(_cents(debt['rate_milli']))} % Zins',
      if (payment > 0) '${_euro(payment)} im Monat' else 'keine feste Rate',
      if (debt['extra'] != true) 'ohne Zusatzzahlung',
    ].join(', ');
  }

  @override
  Widget build(BuildContext context) {
    final data = _data;
    return Scaffold(
      appBar: AppBar(title: const Text('Schuldenplan')),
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
    final items = _maps(data['items']);
    if (items.isEmpty) {
      return const [
        QuietMessage(
          'Keine Schulden gefunden. Kredite legst du unter „Konten“ an; Dispo, '
          'Kreditkarten und PayPal-Raten kommen von selbst dazu.',
        ),
      ];
    }
    final payment = _cents(data['payment_cents']);
    final interest = _cents(data['interest_month_cents']);
    final note = [
      if (payment > 0) '${_euro(payment)} Raten im Monat',
      if (interest > 0) 'davon etwa ${_euro(interest)} Zinsen',
    ].join(', ');
    return [
      AmountHeadline(
        label: 'Offen',
        amount: _euro(data['rest_cents']),
        note: note.isEmpty ? null : note,
        size: 40,
      ),
      const SizedBox(height: 14),
      for (final debt in items)
        ListTile(
          contentPadding: EdgeInsets.zero,
          title: Text('${debt['name']}'),
          subtitle: Text(_debtText(debt)),
          trailing: Text(
            _euro(debt['rest_cents']),
            style: textTheme.titleMedium,
          ),
          onTap:
              _busy ||
                  debt['kind'] == 'paypal' ||
                  (debt['missing'] as List? ?? const []).isNotEmpty
              ? null
              : () => _edit(debt),
        ),
      if (_error != null)
        Padding(
          padding: const EdgeInsets.symmetric(vertical: 8),
          child: Text(_error!, style: TextStyle(color: klar.warn)),
        ),
      if (items.any((debt) => debt['planned'] == true)) ...[
        const SizedBox(height: 18),
        Text('Dein Plan', style: textTheme.titleLarge),
        const SizedBox(height: 10),
        TextField(
          key: const ValueKey('debt-extra'),
          controller: _extra,
          keyboardType: const TextInputType.numberWithOptions(decimal: true),
          decoration: const InputDecoration(
            labelText: 'Zusätzlich im Monat',
            suffixText: '€',
          ),
        ),
        const SizedBox(height: 12),
        TextField(
          key: const ValueKey('debt-once'),
          controller: _once,
          keyboardType: const TextInputType.numberWithOptions(decimal: true),
          decoration: const InputDecoration(
            labelText: 'Einmalig jetzt',
            suffixText: '€',
          ),
        ),
        const SizedBox(height: 12),
        DropdownButtonFormField<String>(
          key: ValueKey('debt-strategy-$_strategy'),
          initialValue: _strategy,
          isExpanded: true,
          decoration: const InputDecoration(labelText: 'Reihenfolge'),
          items: [
            for (final entry in _strategies.entries)
              DropdownMenuItem(value: entry.key, child: Text(entry.value)),
          ],
          onChanged: (value) => setState(() => _strategy = value ?? _strategy),
        ),
        const SizedBox(height: 12),
        FilledButton(
          onPressed: _busy ? null : _save,
          child: const Text('Berechnen'),
        ),
        const SizedBox(height: 18),
        ..._result(context, data),
      ],
      const SizedBox(height: 12),
      Text(
        'Eine Schätzung mit monatlichen Zinsen. Ist eine Schuld weg, fließt '
        'ihre Rate in die nächste. Ob dein Vertrag Sondertilgungen erlaubt und '
        'was sie kosten, steht dort. PayPal-Raten laufen fest mit.',
        style: textTheme.bodySmall,
      ),
    ];
  }

  List<Widget> _result(BuildContext context, Map<String, dynamic> data) {
    final textTheme = Theme.of(context).textTheme;
    final strategy = data['strategy'] as String;
    final otherKey = strategy == 'rate' ? 'small' : 'rate';
    final plans = data['plans'] as Map;
    final plan = plans[strategy] as Map;
    final other = plans[otherKey] as Map;
    if (plan['done'] != true) {
      return [
        Text(
          'So wird ${(plan['open'] as List).join(' und ')} nie abbezahlt: Es '
          'geht zu wenig ab. Trag einen Zusatzbetrag oder eine Rate ein.',
          style: textTheme.bodyMedium?.copyWith(
            color: KlarColors.of(context).warn,
          ),
        ),
      ];
    }
    final months = _cents(plan['months_saved']);
    final saved = _cents(plan['interest_saved_cents']);
    final gap = other['done'] == true
        ? _cents(other['interest_cents']) - _cents(plan['interest_cents'])
        : 0;
    final savings = _cents(data['savings_cents']);
    return [
      Text(
        'Schuldenfrei ${loanMonthYear('${plan['end_date']}')}',
        style: textTheme.headlineSmall,
      ),
      const SizedBox(height: 4),
      Text(
        [
          'Bis dahin ${_euro(plan['interest_cents'])} Zinsen.',
          if ((data['base'] as Map)['done'] != true)
            'Mit den festen Raten allein würdest du nie fertig.'
          else if (months > 0 || saved > 0)
            'Das sind ${months > 0 ? '${loanSpan(months)} früher und ' : ''}'
                '${_euro(saved)} weniger Zinsen als mit den festen Raten '
                'allein.',
          if (gap > 0)
            '„${_strategies[otherKey]}“ würde ${_euro(gap)} mehr Zinsen kosten.'
          else if (gap < 0)
            '„${_strategies[otherKey]}“ würde ${_euro(-gap)} Zinsen sparen.',
        ].join(' '),
        style: textTheme.bodyMedium,
      ),
      const SizedBox(height: 14),
      for (final (index, step) in _maps(plan['steps']).indexed)
        Padding(
          padding: const EdgeInsets.symmetric(vertical: 6),
          child: Row(
            children: [
              Expanded(
                child: Text(
                  '${index + 1}. ${step['name']}',
                  style: textTheme.titleMedium,
                ),
              ),
              Text(
                _cents(step['months']) == 0
                    ? 'sofort'
                    : loanMonthYear('${step['end_date']}'),
                style: textTheme.titleMedium,
              ),
            ],
          ),
        ),
      if (savings > 0) ...[
        const SizedBox(height: 8),
        Text(
          'Auf Tagesgeld und Sparkonten liegen ${_euro(savings)}. Deine '
          'teuerste Schuld kostet '
          '${formatPercentMilli(_cents(data['highest_rate_milli']))} % Zins. '
          'Bringt das Ersparte weniger, lohnt sich ein Teil davon als '
          'einmalige Zahlung. Behalte eine Reserve.',
          style: textTheme.bodyMedium,
        ),
      ],
    ];
  }
}

class _DebtSheet extends StatefulWidget {
  const _DebtSheet({required this.debt});

  final Map<String, dynamic> debt;

  @override
  State<_DebtSheet> createState() => _DebtSheetState();
}

class _DebtSheetState extends State<_DebtSheet> {
  late final _payment = TextEditingController(
    text: _input(_cents(widget.debt['payment_cents'])),
  );
  late final _rate = TextEditingController(
    text: widget.debt['rate_milli'] == null
        ? ''
        : formatPercentMilli(_cents(widget.debt['rate_milli'])),
  );
  late bool _extra = widget.debt['extra'] == true;
  String? _error;

  @override
  void dispose() {
    _payment.dispose();
    _rate.dispose();
    super.dispose();
  }

  void _save() {
    final kind = widget.debt['kind'];
    final payment = _parse(_payment.text);
    if (payment == null) {
      setState(() => _error = 'Bitte gib einen Betrag ein.');
      return;
    }
    final text = _rate.text.trim().replaceAll('%', '').replaceAll(',', '.');
    final rate = double.tryParse(text);
    if (kind == 'card' &&
        text.isNotEmpty &&
        (rate == null || rate < 0 || rate > 30)) {
      setState(() => _error = 'Erlaubt sind 0 bis 30 Prozent.');
      return;
    }
    Navigator.of(context).pop({
      'extra': _extra,
      if (kind != 'loan') 'payment_cents': payment,
      if (kind == 'card' && rate != null) 'rate_milli': (rate * 1000).round(),
    });
  }

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final kind = widget.debt['kind'];
    return SafeArea(
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text('${widget.debt['name']}', style: textTheme.titleLarge),
            const SizedBox(height: 12),
            if (kind == 'card') ...[
              TextField(
                key: const ValueKey('debt-rate'),
                controller: _rate,
                keyboardType: const TextInputType.numberWithOptions(
                  decimal: true,
                ),
                decoration: const InputDecoration(
                  labelText: 'Sollzins im Jahr',
                  suffixText: '%',
                  helperText:
                      'Leer lassen, wenn du die Rechnung jeden Monat ganz '
                      'bezahlst.',
                  helperMaxLines: 2,
                ),
              ),
              const SizedBox(height: 12),
            ],
            if (kind != 'loan')
              TextField(
                key: const ValueKey('debt-payment'),
                controller: _payment,
                keyboardType: const TextInputType.numberWithOptions(
                  decimal: true,
                ),
                decoration: const InputDecoration(
                  labelText: 'So viel zahlst du im Monat zurück',
                  suffixText: '€',
                ),
              ),
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              title: const Text('Zusätzliches Geld darf hier hinein'),
              subtitle: const Text('Sondertilgung ist erlaubt'),
              value: _extra,
              onChanged: (value) => setState(() => _extra = value),
            ),
            if (_error != null)
              Text(
                _error!,
                style: TextStyle(color: KlarColors.of(context).warn),
              ),
            const SizedBox(height: 12),
            FilledButton(onPressed: _save, child: const Text('Übernehmen')),
          ],
        ),
      ),
    );
  }
}
