import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/formatting.dart';
import '../../core/widgets/klar_widgets.dart';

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

typedef _Month = ({int year, int month, int cents});

/// Einkommen der letzten zwölf Monate als Balken. Ein Tipp auf einen Monat zeigt,
/// was dort einging; ohne Auswahl ist es der letzte Monat mit einem Eingang.
class IncomeHistory extends StatefulWidget {
  const IncomeHistory({required this.data, super.key});

  /// Antwort von `/api/v1/incomes/history`.
  final Map<String, dynamic> data;

  @override
  State<IncomeHistory> createState() => _IncomeHistoryState();
}

class _IncomeHistoryState extends State<IncomeHistory> {
  static const _chartHeight = 96.0;

  int? _selected;

  static List<_Month> _read(dynamic raw) {
    final months = <_Month>[];
    if (raw is! List) return months;
    for (final item in raw.whereType<Map>()) {
      final day = DateTime.tryParse('${item['month']}-01');
      final cents = item['cents'];
      if (day == null || cents is! int) continue;
      months.add((year: day.year, month: day.month, cents: cents));
    }
    return months;
  }

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    final months = _read(widget.data['months']);
    final filled = months.where((month) => month.cents > 0).length;
    if (filled == 0) return const SizedBox.shrink();
    if (filled == 1) {
      return Padding(
        padding: const EdgeInsets.only(bottom: 18),
        child: Text(
          'Der Verlauf erscheint ab dem zweiten Monat mit einem Eingang.',
          style: textTheme.bodySmall,
        ),
      );
    }
    final selected = _selected != null && _selected! < months.length
        ? _selected!
        : months.lastIndexWhere((month) => month.cents > 0);
    final shown = months[selected];
    final highest = months.map((month) => month.cents).reduce(math.max);
    final average = widget.data['average_cents'];

    return Padding(
      padding: const EdgeInsets.only(bottom: 18),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const SectionTitle('Verlauf'),
          const SizedBox(height: 10),
          SoftPanel(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Row(
                  children: [
                    Expanded(
                      child: Text(
                        '${_monthNames[shown.month - 1]} ${shown.year}',
                        style: textTheme.bodyMedium,
                      ),
                    ),
                    Text(
                      formatEuro(shown.cents / 100),
                      style: textTheme.titleMedium,
                    ),
                  ],
                ),
                const SizedBox(height: 14),
                Row(
                  children: [
                    for (var index = 0; index < months.length; index++)
                      Expanded(
                        child: _bar(
                          months[index],
                          selected: index == selected,
                          highest: highest,
                          klar: klar,
                          textTheme: textTheme,
                          onTap: () => setState(() => _selected = index),
                        ),
                      ),
                  ],
                ),
                if (average is int && average > 0) ...[
                  const SizedBox(height: 12),
                  Text(
                    'Im Schnitt ${formatEuro(average / 100)} im Monat',
                    style: textTheme.bodySmall,
                  ),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _bar(
    _Month month, {
    required bool selected,
    required int highest,
    required KlarColors klar,
    required TextTheme textTheme,
    required VoidCallback onTap,
  }) {
    final name = _monthNames[month.month - 1];
    return Semantics(
      button: true,
      selected: selected,
      label: '$name ${month.year}, ${formatEuro(month.cents / 100)}',
      excludeSemantics: true,
      onTap: onTap,
      child: GestureDetector(
        behavior: HitTestBehavior.opaque,
        onTap: onTap,
        child: Column(
          children: [
            SizedBox(
              height: _chartHeight,
              child: Align(
                alignment: Alignment.bottomCenter,
                child: Container(
                  width: 12,
                  height: math.max(3.0, _chartHeight * month.cents / highest),
                  decoration: BoxDecoration(
                    color: selected
                        ? klar.accent
                        : klar.accent.withValues(alpha: 0.35),
                    borderRadius: BorderRadius.circular(6),
                  ),
                ),
              ),
            ),
            const SizedBox(height: 6),
            Text(
              name.substring(0, 1),
              style: textTheme.bodySmall?.copyWith(
                color: selected ? klar.ink : null,
                fontWeight: selected ? FontWeight.w700 : null,
              ),
            ),
          ],
        ),
      ),
    );
  }
}
