import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/formatting.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/networking/mobile_models.dart';
import '../../core/widgets/klar_widgets.dart';
import 'account_edit_sheet.dart';
import 'loan_curve.dart';

/// Öffnet den Tilgungsplan eines Kredits.
Future<void> showLoanSheet(
  BuildContext context, {
  required MobileConnectionController controller,
  required int accountId,
  required String name,
  VoidCallback? onEditValue,
}) => showModalBottomSheet<void>(
  context: context,
  isScrollControlled: true,
  showDragHandle: true,
  builder: (context) => Padding(
    padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
    child: LoanSheet(
      controller: controller,
      accountId: accountId,
      name: name,
      onEditValue: onEditValue,
    ),
  ),
);

String _span(int months) {
  final years = months ~/ 12;
  final rest = months % 12;
  final parts = [
    if (years > 0) '$years ${years == 1 ? 'Jahr' : 'Jahre'}',
    if (rest > 0) '$rest ${rest == 1 ? 'Monat' : 'Monate'}',
  ];
  return parts.isEmpty ? 'sofort' : parts.join(' und ');
}

String _percent(int milli) {
  final text = (milli / 1000)
      .toStringAsFixed(3)
      .replaceFirst(RegExp(r'0+$'), '')
      .replaceFirst(RegExp(r'\.$'), '');
  return text.replaceAll('.', ',');
}

String _monthYear(String value) {
  final date = DateTime.tryParse(value);
  if (date == null) return value;
  return '${date.month.toString().padLeft(2, '0')}/${date.year}';
}

int _whole(dynamic value) => value is int ? value : 0;

/// Was die gebuchten Raten über die Schätzung sagen; null, wenn es noch nichts
/// zu vergleichen gibt. Der zweite Wert ist true, wenn eine Rate fehlt.
(String, bool)? bookedRatesText(Map<String, dynamic> plan) {
  final booked = plan['booked'];
  if (booked is! Map || _whole(booked['expected']) == 0) return null;
  final payment = formatEuro(_whole(plan['payment_cents']) / 100);
  final count = _whole(booked['count']);
  final expected = _whole(booked['expected']);
  final counterparty = booked['counterparty'];
  final to = counterparty is String ? ' an $counterparty' : '';
  final linked = booked['linked'] == true;
  if (linked) {
    final missing = booked['missing'] is List
        ? (booked['missing'] as List).whereType<String>().toList()
        : const <String>[];
    if (count == 0) {
      return ('Seit dem Eintrag ist noch keine Abbuchung$to gebucht.', true);
    }
    if (missing.isEmpty) {
      return (
        '✓ Jede Abbuchung$to zählt als Rate. Seit dem Eintrag sind alle '
            '$expected ${expected == 1 ? 'Rate' : 'Raten'} gebucht.',
        false,
      );
    }
    final months = [
      for (final month in missing)
        month.length == 7
            ? '${month.substring(5)}/${month.substring(0, 4)}'
            : month,
    ];
    return (
      'Jede Abbuchung$to zählt als Rate. Für ${months.join(', ')} ist keine '
          'gebucht; die Restschuld rechnet nur mit den gebuchten.',
      true,
    );
  }
  if (count == 0) {
    return (
      'Keine Abbuchung über genau $payment gefunden. Die Schätzung nimmt an, '
          'dass jede Rate gezahlt wurde.',
      false,
    );
  }
  final other = booked['other'] is List
      ? (booked['other'] as List).whereType<Map>().toList()
      : const <Map>[];
  final otherParts = [
    for (final item in other)
      '${formatEuro(_whole(item['cents']) / 100)} am '
          '${formatShortDate(item['date']?.toString() ?? '')}',
  ];
  final otherText = otherParts.isEmpty
      ? ''
      : ' Weitere Zahlungen$to: ${otherParts.join(', ')}. War das eine '
            'Sondertilgung, trag die Restschuld neu ein.';
  final missing = booked['missing'] is List
      ? (booked['missing'] as List).whereType<String>().toList()
      : const <String>[];
  if (missing.isEmpty) {
    return (
      '✓ Alle $expected ${expected == 1 ? 'Rate' : 'Raten'} seit dem Eintrag '
          'sind gebucht$to.$otherText',
      false,
    );
  }
  final months = [
    for (final month in missing)
      month.length == 7
          ? '${month.substring(5)}/${month.substring(0, 4)}'
          : month,
  ];
  final rest = formatEuro(_whole(booked['rest_cents']) / 100);
  return (
    'Für ${months.join(', ')} ist keine Abbuchung über $payment$to gebucht. '
        'Nach den gebuchten Raten wären es heute $rest.$otherText',
    true,
  );
}

/// Kreditbetrag mit Beginn und Anzahlung, etwa „24.000,00 € seit 12/2025,
/// Anzahlung 5.000,00 €“; null ohne Kreditbetrag.
String? contractText(Map<String, dynamic> plan) {
  final amount = plan['loan_amount_cents'];
  if (amount is! int) return null;
  final start = plan['loan_start'];
  final down = plan['loan_down_cents'];
  return [
    '${formatEuro(amount / 100)}'
        '${start is String ? ' seit ${_monthYear(start)}' : ''}',
    if (down is int && down > 0) 'Anzahlung ${formatEuro(down / 100)}',
  ].join(', ');
}

/// Vorschlag für den Kreditbeginn aus der ersten verknüpften Rate, etwa
/// „Erste Rate am 01.03.2024 gefunden.“; null ohne Vorschlag.
String? startHintText(Map<String, dynamic> plan) {
  final hint = plan['start_hint'];
  if (hint is! Map || hint['date'] is! String) return null;
  final found =
      'Erste Rate am ${_dayMonthYear(hint['date'] as String)} gefunden.';
  if (hint['older'] == true) {
    return '$found Deine Buchungen reichen nicht weiter zurück, der Kredit '
        'läuft wahrscheinlich schon länger.';
  }
  return found;
}

String _dayMonthYear(String value) {
  final parts = value.split('-');
  if (parts.length != 3) return value;
  return '${parts[2]}.${parts[1]}.${parts[0]}';
}

/// Laufzeit laut Vertrag und wie viel davon um ist; null ohne Beginn und Ende.
String? termText(Map<String, dynamic> plan) {
  final term = plan['term_months'];
  if (term is! int || term <= 0) return null;
  final elapsed = _whole(plan['elapsed_months']).clamp(0, term);
  if (elapsed == 0) return '${_span(term)}, gerade begonnen';
  return '${_span(term)}, davon ${_span(elapsed)} um '
      '(${(elapsed / term * 100).round()} %)';
}

/// Der Sachwert hinter dem Kredit: Wert heute und geschätzt am Kreditende,
/// bei einem Ballonkredit verglichen mit der Schlussrate; null ohne Sachwert.
String? assetText(Map<String, dynamic> plan) {
  final asset = plan['asset'];
  if (asset is! Map) return null;
  final name = asset['name']?.toString() ?? 'Sachwert';
  final value = asset['value_cents'];
  final end = asset['end_value_cents'];
  final balloon = plan['balloon_cents'];
  return [
    value is int ? '$name, heute ${formatEuro(value / 100)}' : name,
    if (end is int) 'am Kreditende geschätzt ${formatEuro(end / 100)}',
    if (end is int && balloon is int)
      end >= balloon
          ? 'deckt die Schlussrate'
          : 'deckt die Schlussrate nicht (${formatEuro((balloon - end) / 100)} fehlen)',
  ].join(', ');
}

/// Die Schlussrate eines Ballonkredits mit Fälligkeit, dazu der Wert laut
/// Vertrag, wenn er abweicht.
String balloonText(Map<String, dynamic> plan) {
  final cents = _whole(plan['balloon_cents']);
  final due = formatShortDate(plan['balloon_on']?.toString() ?? '');
  final contract = plan['balloon_contract_cents'];
  final differs = contract is int && (contract - cents).abs() >= 100;
  return '${formatEuro(cents / 100)} am $due'
      '${differs ? ' (laut Vertrag ${formatEuro(contract / 100)})' : ''}';
}

class LoanSheet extends StatefulWidget {
  const LoanSheet({
    required this.controller,
    required this.accountId,
    required this.name,
    this.onEditValue,
    super.key,
  });

  final MobileConnectionController controller;
  final int accountId;
  final String name;

  /// Öffnet das Formular für die Restschuld; der Plan schließt sich vorher.
  final VoidCallback? onEditValue;

  @override
  State<LoanSheet> createState() => _LoanSheetState();
}

class _LoanSheetState extends State<LoanSheet> {
  final _extra = TextEditingController();
  Map<String, dynamic>? _plan;
  Map<String, dynamic>? _extraResult;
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
    super.dispose();
  }

  Future<void> _load() async {
    final result = await widget.controller.readOnce(
      (api) => api.loanPlan(widget.accountId),
    );
    if (!mounted) return;
    setState(() {
      _plan = result.data;
      _error = result.error;
    });
  }

  Future<void> _calculate() async {
    final cents = parseAmountToCents(_extra.text);
    if (cents == null) {
      setState(() => _error = 'Bitte einen Betrag größer als 0 eingeben.');
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    final result = await widget.controller.readOnce(
      (api) => api.loanPlan(widget.accountId, extraCents: cents),
    );
    if (!mounted) return;
    final extra = result.data?['extra'];
    setState(() {
      _busy = false;
      _error = result.error;
      _extraResult = extra is Map ? Map<String, dynamic>.from(extra) : null;
    });
  }

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final plan = _plan;
    return SafeArea(
      child: ConstrainedBox(
        constraints: BoxConstraints(
          maxHeight: MediaQuery.sizeOf(context).height * 0.85,
        ),
        child: ListView(
          shrinkWrap: true,
          padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
          children: [
            Text('Tilgungsplan ${widget.name}', style: textTheme.titleLarge),
            if (widget.onEditValue != null || _canEditTerms)
              Wrap(
                spacing: 4,
                children: [
                  if (widget.onEditValue != null)
                    TextButton(
                      onPressed: () {
                        Navigator.of(context).pop();
                        widget.onEditValue!();
                      },
                      child: const Text('Restschuld eintragen'),
                    ),
                  if (_canEditTerms)
                    TextButton(
                      onPressed: _editTerms,
                      child: const Text('Zins und Rate'),
                    ),
                ],
              ),
            const SizedBox(height: 12),
            if (plan == null && _error == null)
              const Center(child: CircularProgressIndicator())
            else if (plan == null)
              QuietMessage(_error!)
            else
              ..._content(context, plan),
          ],
        ),
      ),
    );
  }

  int _int(dynamic value) => value is int ? value : 0;

  bool get _canEditTerms => widget.controller.canManageAccounts;

  /// Kreditbetrag, Beginn, Anzahlung und Laufzeit laut Vertrag, soweit bekannt.
  List<Widget> _contractFacts(Map<String, dynamic> plan) => [
    if (contractText(plan) case final String text) _Fact('Kredit', text),
    if (termText(plan) case final String text) _Fact('Laufzeit', text),
    if (assetText(plan) case final String text) _Fact('Gegenwert', text),
  ];

  /// Mit wem die Rate verknüpft ist, mit Knopf zum Lösen; ohne Verknüpfung ein Tipp.
  Widget _payeeRow(BuildContext context, Map<String, dynamic> plan) {
    if (!widget.controller.canLinkLoans) return const SizedBox.shrink();
    final payee = plan['payee'];
    final textTheme = Theme.of(context).textTheme;
    if (payee is! String) {
      return Padding(
        padding: const EdgeInsets.only(top: 6),
        child: Text(
          'Tipp: Öffne unter Umsätze eine Abbuchung der Rate und wähle '
          '„Rate für Kredit“. Dann zählt jede Abbuchung an diesen Empfänger, '
          'auch wenn der Betrag schwankt.',
          style: textTheme.bodySmall,
        ),
      );
    }
    final hint = startHintText(plan);
    final hintDate = plan['start_hint'] is Map
        ? (plan['start_hint'] as Map)['date']
        : null;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Expanded(child: _Fact('Rate geht an', payee)),
            TextButton(
              onPressed: _busy ? null : _unlink,
              child: const Text('Lösen'),
            ),
          ],
        ),
        if (hint != null)
          Padding(
            padding: const EdgeInsets.only(top: 4),
            child: Row(
              children: [
                Expanded(child: Text(hint, style: textTheme.bodySmall)),
                if (_canEditTerms && hintDate is String)
                  TextButton(
                    onPressed: _busy ? null : () => _takeStart(hintDate),
                    child: const Text('Als Beginn übernehmen'),
                  ),
              ],
            ),
          ),
      ],
    );
  }

  /// Trägt die erste gefundene Rate als Kreditbeginn ein.
  Future<void> _takeStart(String on) async {
    setState(() => _busy = true);
    final error = await widget.controller.updateAccount(widget.accountId, {
      'loan_start': on,
    });
    if (!mounted) return;
    setState(() {
      _busy = false;
      _error = error;
    });
    if (error == null) await _load();
  }

  Future<void> _unlink() async {
    setState(() => _busy = true);
    final error = await widget.controller.linkLoanPayee(widget.accountId, null);
    if (!mounted) return;
    setState(() {
      _busy = false;
      _error = error;
    });
    if (error == null) await _load();
  }

  /// Schließt den Plan und öffnet Sollzins und Monatsrate des Kredits.
  void _editTerms() {
    final navigator = Navigator.of(context);
    final parent = navigator.context;
    navigator.pop();
    showAccountEditSheet(
      parent,
      controller: widget.controller,
      accountId: widget.accountId,
      name: widget.name,
      loan: true,
    );
  }

  /// Restschuld über die Zeit, sobald es mindestens zwei Punkte gibt.
  List<Widget> _curve(BuildContext context, Map<String, dynamic> plan) {
    final points = loanPoints(plan);
    if (points.length < 2) return const [];
    final start = plan['start_cents'];
    final today = plan['today_cents'] ?? plan['entered_cents'];
    final paid = start is int && today is int ? start - today : 0;
    return [
      const SizedBox(height: 18),
      Text('Verlauf', style: Theme.of(context).textTheme.titleMedium),
      const SizedBox(height: 8),
      LoanCurve(points: points),
      if (paid > 0 && start is int) ...[
        const SizedBox(height: 6),
        Text(
          'Seit ${formatShortDate(plan['start_on']?.toString() ?? '')} '
          '${formatEuro(paid / 100)} getilgt '
          '(${(paid / start * 100).round()} % von '
          '${formatEuro(start / 100)}). Durchgezogen: eingetragen und bis '
          'heute geschätzt, gestrichelt: der Plan.',
          style: Theme.of(context).textTheme.bodySmall,
        ),
      ],
    ];
  }

  List<Widget> _content(BuildContext context, Map<String, dynamic> plan) {
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    if (plan['ready'] != true) {
      const needs = {
        'rate': 'den Sollzins',
        'payment': 'die Monatsrate',
        'balance': 'die Restschuld',
        'end': 'das Laufzeitende',
      };
      final missing = plan['missing'] is List
          ? (plan['missing'] as List).map((item) => needs[item] ?? '$item')
          : const <String>[];
      final entered = plan['entered_cents'];
      final where = _canEditTerms || widget.onEditValue != null
          ? 'Trag es oben ein, dann rechnet Kassensturz Restlaufzeit und '
                'Restschuld jeden Monat weiter.'
          : 'Eintragen geht in Kassensturz in Home Assistant am Konto.';
      return [
        if (entered is int) ...[
          AmountHeadline(
            label: 'Restschuld',
            amount: formatEuro(entered / 100),
            note:
                'eingetragen am '
                '${formatShortDate(plan['entered_on']?.toString() ?? '')}',
            size: 36,
          ),
          const SizedBox(height: 12),
        ],
        Text(
          'Für den Tilgungsplan fehlt noch: ${missing.join(', ')}. $where',
          style: textTheme.bodyMedium,
        ),
        _payeeRow(context, plan),
        ..._curve(context, plan),
      ];
    }
    final today = _int(plan['today_cents']);
    final since = _int(plan['months_since_entry']);
    if (plan['covers_interest'] != true) {
      return [
        AmountHeadline(
          label: 'Restschuld',
          amount: formatEuro(today / 100),
          size: 36,
        ),
        const SizedBox(height: 12),
        Text(
          'Die Rate deckt die Zinsen nicht: Im Monat fallen '
          '${formatEuro(_int(plan['first_interest_cents']) / 100)} Zinsen an, '
          'die Rate beträgt ${formatEuro(_int(plan['payment_cents']) / 100)}. '
          'So wächst die Schuld.',
          style: textTheme.bodyMedium?.copyWith(color: klar.warn),
        ),
      ];
    }
    final end = plan['end_date'];
    final extra = _extraResult;
    final years = plan['years'] is List
        ? (plan['years'] as List).whereType<Map>().toList()
        : const <Map>[];
    return [
      AmountHeadline(
        label: plan['payee'] is String
            ? 'Restschuld nach gebuchten Raten'
            : since > 0
            ? 'Restschuld, geschätzt'
            : 'Restschuld',
        amount: formatEuro(today / 100),
        note: since > 0
            ? 'Eingetragen waren '
                  '${formatEuro(_int(plan['entered_cents']) / 100)} am '
                  '${formatShortDate(plan['entered_on']?.toString() ?? '')}, '
                  'seitdem $since ${since == 1 ? 'Monat' : 'Monate'}.'
            : null,
        size: 36,
      ),
      if (bookedRatesText(plan) case (final text, final missing)) ...[
        const SizedBox(height: 10),
        Text(
          text,
          style: textTheme.bodySmall?.copyWith(
            color: missing ? klar.warn : null,
          ),
        ),
      ],
      ..._curve(context, plan),
      const SizedBox(height: 14),
      ..._contractFacts(plan),
      _Fact('Sollzins', '${_percent(_int(plan['rate_milli']))} % pro Jahr'),
      _Fact(
        'Monatsrate',
        '${formatEuro(_int(plan['payment_cents']) / 100)}'
            '${plan['payment_from_bookings'] == true ? ' (letzte Abbuchung)' : ''}'
            ', davon zurzeit '
            '${formatEuro(_int(plan['first_interest_cents']) / 100)} Zinsen',
      ),
      _payeeRow(context, plan),
      _Fact(
        plan['balloon_on'] is String ? 'Raten bis' : 'Fertig',
        end is String
            ? '${_monthYear(end)}, in ${_span(_int(plan['months']))}'
            : 'in mehr als 60 Jahren',
      ),
      if (plan['balloon_on'] is String) _Fact('Schlussrate', balloonText(plan)),
      _Fact('Noch Zinsen', formatEuro(_int(plan['interest_cents']) / 100)),
      const SizedBox(height: 18),
      Text('Sondertilgung', style: textTheme.titleMedium),
      const SizedBox(height: 8),
      Row(
        children: [
          Expanded(
            child: TextField(
              controller: _extra,
              enabled: !_busy,
              keyboardType: const TextInputType.numberWithOptions(
                decimal: true,
              ),
              decoration: const InputDecoration(labelText: 'Betrag in Euro'),
              onSubmitted: (_) => _calculate(),
            ),
          ),
          const SizedBox(width: 10),
          FilledButton(
            onPressed: _busy ? null : _calculate,
            child: const Text('Rechnen'),
          ),
        ],
      ),
      if (_error != null) ...[
        const SizedBox(height: 8),
        Text(_error!, style: textTheme.bodySmall?.copyWith(color: klar.warn)),
      ],
      if (extra != null) ...[
        const SizedBox(height: 12),
        OutlinedPanel(
          child: Text(
            extra['balloon_cents'] is int
                ? 'Die Schlussrate sinkt auf '
                      '${formatEuro(_int(extra['balloon_cents']) / 100)}. Du '
                      'sparst ${formatEuro(_int(extra['interest_saved_cents']) / 100)} '
                      'Zinsen. Ob du ohne Gebühr sondertilgen darfst, steht im '
                      'Vertrag.'
                : _int(extra['months']) == 0
                ? 'Damit wäre der Kredit sofort getilgt.'
                : 'Fertig ${_monthYear(extra['end_date']?.toString() ?? '')}, '
                      '${_span(_int(extra['months_saved']))} früher. Du '
                      'sparst ${formatEuro(_int(extra['interest_saved_cents']) / 100)} '
                      'Zinsen. Ob du ohne Gebühr sondertilgen darfst, steht im '
                      'Vertrag.',
            style: textTheme.bodyMedium,
          ),
        ),
      ],
      if (years.isNotEmpty) ...[
        const SizedBox(height: 18),
        Text('Plan je Jahr', style: textTheme.titleMedium),
        const SizedBox(height: 6),
        for (final year in years.take(40))
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 5),
            child: Row(
              children: [
                SizedBox(width: 52, child: Text('${year['year']}')),
                Expanded(
                  child: Text(
                    '${formatEuro(_int(year['paid_cents']) / 100)} gezahlt, '
                    'davon ${formatEuro(_int(year['interest_cents']) / 100)} '
                    'Zinsen',
                    style: textTheme.bodySmall,
                  ),
                ),
                Text(formatEuro(_int(year['rest_cents']) / 100)),
              ],
            ),
          ),
      ],
      const SizedBox(height: 12),
      Text(
        'Geschätzt mit monatlicher Verrechnung und gleichbleibendem Zins. '
        'Verbindlich ist der Auszug der Bank.',
        style: textTheme.bodySmall,
      ),
    ];
  }
}

class _Fact extends StatelessWidget {
  const _Fact(this.label, this.value);

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(width: 110, child: Text(label, style: textTheme.bodySmall)),
          Expanded(child: Text(value, style: textTheme.bodyMedium)),
        ],
      ),
    );
  }
}
