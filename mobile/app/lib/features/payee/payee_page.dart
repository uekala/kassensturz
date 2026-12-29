import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/formatting.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/networking/mobile_models.dart';
import '../../core/widgets/klar_widgets.dart';
import '../transactions/transaction_editor_page.dart';

const _monthInitials = [
  'J',
  'F',
  'M',
  'A',
  'M',
  'J',
  'J',
  'A',
  'S',
  'O',
  'N',
  'D',
];

int _int(dynamic value) => value is int ? value : 0;

List<Map<String, dynamic>> _maps(dynamic value) {
  if (value is! List) return const [];
  return value.whereType<Map>().map(Map<String, dynamic>.from).toList();
}

String _euro(int cents) => formatEuro(cents / 100);

/// Die Sätze unter der Summe, aus den Zahlen, die der Server sendet.
/// [income] gilt für einen Zahler, etwa den Arbeitgeber: Dann ist Geld
/// hereingekommen statt hinausgegangen.
String payeeText(Map<String, dynamic> data, {required bool income}) {
  final lines = <String>[];
  final average = _int(data['average_cents']).abs();
  final count = _int(data['count_12']);
  if (average > 0) {
    lines.add(
      'Im Schnitt ${_euro(average)} im Monat'
      '${income ? ' erhalten' : ''}.',
    );
  }
  if (!income && count > 0) {
    lines.add(
      count == 1
          ? 'Einmal in den letzten zwölf Monaten, '
                '${_euro(_int(data['average_ticket_cents']))} je Zahlung.'
          : '$count Mal in den letzten zwölf Monaten, im Schnitt '
                '${_euro(_int(data['average_ticket_cents']))} je Zahlung.',
    );
  }
  final previous = _int(data['last_year_same_cents']);
  final year = _int(data['year_cents']);
  if (previous != 0) {
    final change = year.abs() - previous.abs();
    lines.add(
      change.abs() < 500
          ? 'Etwa so viel wie im Vorjahr bis heute.'
          : '${_euro(change.abs())} ${change > 0 ? 'mehr' : 'weniger'} als '
                'im Vorjahr bis heute.',
    );
  }
  final first = data['first_date'];
  if (first is String && first.isNotEmpty) {
    lines.add('Erste Buchung am ${formatShortDate(first)}.');
  }
  return lines.join(' ');
}

/// Alle Buchungen bei einem Empfänger: was im Monat und im Jahr dorthin ging,
/// die letzten zwölf Monate und die letzten Buchungen. Alle Zahlen kommen vom
/// Server; die Seite behält nichts auf dem Gerät.
class PayeePage extends StatefulWidget {
  const PayeePage({required this.controller, required this.name, super.key});

  final MobileConnectionController controller;
  final String name;

  @override
  State<PayeePage> createState() => _PayeePageState();
}

class _PayeePageState extends State<PayeePage> {
  Map<String, dynamic>? _data;
  String? _error;
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    final controller = widget.controller;
    final part = controller.canFilterParts ? controller.viewPart : null;
    final result = await controller.readOnce(
      (api) => api.payee(widget.name, part: part),
    );
    if (!mounted) return;
    setState(() {
      _loading = false;
      _error = result.error;
      if (result.data != null) _data = result.data;
    });
  }

  Future<void> _open(Map<String, dynamic> item) async {
    final ServerTransaction existing;
    try {
      existing = ServerTransaction.fromJson(item);
    } on FormatException {
      return;
    }
    final saved = await Navigator.of(context).push<bool>(
      MaterialPageRoute(
        builder: (_) => TransactionEditorPage(
          controller: widget.controller,
          existing: existing,
        ),
      ),
    );
    if (saved == true) _load();
  }

  Future<void> _separate(String name, {required bool separate}) async {
    final error = await widget.controller.separatePayee(
      name,
      separate: separate,
    );
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(
          error ?? (separate ? 'Getrennt.' : 'Wieder zusammengefasst.'),
        ),
      ),
    );
    if (error == null) _load();
  }

  /// Welche Schreibweisen hier als ein Empfänger zählen, je mit „Trennen“.
  /// Ein getrennter Empfänger lässt sich wieder zusammenfassen.
  List<Widget> _grouping(Map<String, dynamic> data, TextTheme textTheme) {
    if (!widget.controller.canGroupPayees) return const [];
    final variants = _maps(data['variants']);
    if (data['separated'] == true) {
      return [
        const SizedBox(height: 26),
        const SectionTitle('Ähnliche Namen'),
        const SizedBox(height: 6),
        Text(
          'Dieser Empfänger steht für sich und wird nicht mit ähnlichen '
          'Namen zusammengefasst.',
          style: textTheme.bodySmall,
        ),
        Align(
          alignment: Alignment.centerLeft,
          child: TextButton(
            onPressed: () => _separate(
              data['name']?.toString() ?? widget.name,
              separate: false,
            ),
            child: const Text('Wieder zusammenfassen'),
          ),
        ),
      ];
    }
    if (variants.length < 2) return const [];
    return [
      const SizedBox(height: 26),
      const SectionTitle('Zusammengefasst'),
      const SizedBox(height: 6),
      Text(
        'Diese Schreibweisen zählen als ein Empfänger. Gehört eine nicht '
        'dazu, trenne sie.',
        style: textTheme.bodySmall,
      ),
      const SizedBox(height: 6),
      for (final variant in variants)
        Row(
          children: [
            Expanded(
              child: Text(
                '${variant['name']} (${_int(variant['count'])})',
                style: textTheme.bodyMedium,
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
              ),
            ),
            TextButton(
              onPressed: () =>
                  _separate(variant['name']?.toString() ?? '', separate: true),
              child: const Text('Trennen'),
            ),
          ],
        ),
    ];
  }

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    final data = _data;
    final name = data?['name']?.toString() ?? widget.name;
    final months = _maps(data?['months']);
    var total = 0;
    for (final month in months) {
      total += _int(month['cents']);
    }
    final income = total < 0;
    final recent = _maps(data?['recent']);
    final text = data == null ? '' : payeeText(data, income: income);

    return Scaffold(
      appBar: AppBar(
        title: Text(name, maxLines: 1, overflow: TextOverflow.ellipsis),
      ),
      body: RefreshIndicator(
        onRefresh: _load,
        child: ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: const EdgeInsets.fromLTRB(20, 4, 20, 32),
          children: [
            if (_loading)
              const LinearProgressIndicator(minHeight: 2)
            else
              const SizedBox(height: 2),
            if (_error != null) ...[
              const SizedBox(height: 10),
              Text(
                _error!,
                style: textTheme.bodySmall?.copyWith(color: klar.warn),
              ),
            ],
            const SizedBox(height: 14),
            if (data == null)
              QuietMessage(_loading ? 'Wird geladen …' : 'Nichts zu zeigen.')
            else if (_int(data['count']) == 0)
              const QuietMessage('Keine Buchungen bei diesem Empfänger.')
            else ...[
              AmountHeadline(
                label: income ? 'Erhalten in diesem Jahr' : 'In diesem Jahr',
                amount: _euro(_int(data['year_cents']).abs()),
                note:
                    'Diesen Monat ${_euro(_int(data['month_cents']).abs())}'
                    ' · Vorjahr '
                    '${_euro(_int(data['last_year_cents']).abs())}',
                size: 40,
              ),
              if (text.isNotEmpty) ...[
                const SizedBox(height: 12),
                Text(text, style: textTheme.bodyMedium),
              ],
              const SizedBox(height: 24),
              const SectionTitle('Letzte zwölf Monate'),
              const SizedBox(height: 12),
              PayeeMonthBars(months: months, income: income),
              const SizedBox(height: 26),
              const SectionTitle('Buchungen'),
              const SizedBox(height: 6),
              for (final item in recent)
                EntryRow(
                  title: formatShortDate(
                    item['booking_date']?.toString() ?? '',
                  ),
                  detail: _detail(item),
                  amount: formatSignedEuro(_int(item['amount_cents']) / 100),
                  positive: _int(item['amount_cents']) > 0,
                  onTap: () => _open(item),
                ),
              if (_int(data['count']) > recent.length) ...[
                const SizedBox(height: 10),
                Text(
                  'Die letzten ${recent.length} von '
                  '${_int(data['count'])} Buchungen.',
                  style: textTheme.bodySmall,
                ),
              ],
              ..._grouping(data, textTheme),
            ],
          ],
        ),
      ),
    );
  }

  static String _detail(Map<String, dynamic> item) {
    final category = item['category'];
    return <String>[
      if (category is Map && category['name'] is String)
        category['name'] as String,
      if (item['account_name'] is String) item['account_name'] as String,
    ].join(' · ');
  }
}

/// Zwölf schmale Balken, einer je Monat, der höchste füllt die Höhe.
class PayeeMonthBars extends StatelessWidget {
  const PayeeMonthBars({required this.months, this.income = false, super.key});

  final List<Map<String, dynamic>> months;
  final bool income;

  static const _chartHeight = 96.0;

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    int value(Map<String, dynamic> item) =>
        math.max(0, income ? -_int(item['cents']) : _int(item['cents']));
    var highest = 1;
    for (final item in months) {
      highest = math.max(highest, value(item));
    }

    String initial(dynamic key) {
      if (key is! String || key.length < 7) return '';
      final month = int.tryParse(key.substring(5, 7));
      if (month == null || month < 1 || month > 12) return '';
      return _monthInitials[month - 1];
    }

    return Row(
      crossAxisAlignment: CrossAxisAlignment.end,
      children: [
        for (final item in months)
          Expanded(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                SizedBox(
                  height: _chartHeight,
                  child: Align(
                    alignment: Alignment.bottomCenter,
                    child: Container(
                      width: 10,
                      height: math.max(
                        2.0,
                        _chartHeight * value(item) / highest,
                      ),
                      decoration: BoxDecoration(
                        color: income ? klar.accent : klar.ink,
                        borderRadius: BorderRadius.circular(5),
                      ),
                    ),
                  ),
                ),
                const SizedBox(height: 6),
                Text(initial(item['month']), style: textTheme.bodySmall),
              ],
            ),
          ),
      ],
    );
  }
}
