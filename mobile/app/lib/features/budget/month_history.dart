import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/formatting.dart';
import '../../core/networking/mobile_connection_controller.dart';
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

/// Beträge der letzten zwölf Monate als Balken. Ein Tipp auf einen Monat zeigt
/// seinen Betrag; ohne Auswahl ist es der letzte Monat mit einer Buchung.
class MonthHistory extends StatefulWidget {
  const MonthHistory({
    required this.data,
    required this.hint,
    this.averageNote = '',
    super.key,
  });

  /// `months` und `average_cents` vom Server, bei Budgets auch `limit_cents`:
  /// Darauf liegt eine Linie, Monate darüber sind orange.
  final Map<String, dynamic> data;

  /// Steht statt der Balken da, solange nur ein Monat Buchungen hat.
  final String hint;

  /// Folgt auf „Im Schnitt … im Monat“.
  final String averageNote;

  @override
  State<MonthHistory> createState() => _MonthHistoryState();
}

class _MonthHistoryState extends State<MonthHistory> {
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
        child: Text(widget.hint, style: textTheme.bodySmall),
      );
    }
    final selected = _selected != null && _selected! < months.length
        ? _selected!
        : months.lastIndexWhere((month) => month.cents > 0);
    final shown = months[selected];
    final rawLimit = widget.data['limit_cents'];
    final limit = rawLimit is int ? rawLimit : 0;
    final highest = months.map((month) => month.cents).fold(limit, math.max);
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
                Stack(
                  children: [
                    Row(
                      children: [
                        for (var index = 0; index < months.length; index++)
                          Expanded(
                            child: _bar(
                              months[index],
                              selected: index == selected,
                              highest: highest,
                              limit: limit,
                              klar: klar,
                              textTheme: textTheme,
                              onTap: () => setState(() => _selected = index),
                            ),
                          ),
                      ],
                    ),
                    if (limit > 0)
                      Positioned(
                        left: 0,
                        right: 0,
                        top: _chartHeight * (1 - limit / highest),
                        child: IgnorePointer(
                          child: Container(height: 1, color: klar.mutedInk),
                        ),
                      ),
                  ],
                ),
                if (average is int && average > 0) ...[
                  const SizedBox(height: 12),
                  Text(
                    'Im Schnitt ${formatEuro(average / 100)} im Monat'
                    '${widget.averageNote}',
                    style: textTheme.bodySmall,
                  ),
                ],
                if (limit > 0) ...[
                  const SizedBox(height: 4),
                  Text(
                    'Linie: deine heutigen Budgets, zusammen '
                    '${formatEuro(limit / 100)}',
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
    required int limit,
    required KlarColors klar,
    required TextTheme textTheme,
    required VoidCallback onTap,
  }) {
    final name = _monthNames[month.month - 1];
    final color = limit > 0 && month.cents > limit ? klar.warn : klar.accent;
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
                    color: selected ? color : color.withValues(alpha: 0.35),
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

/// Der Verlauf unter „Planung → Budgets“. Lädt sich neu, sobald neue Übersichtsdaten
/// da sind, etwa nach einem geänderten Budget.
class BudgetHistory extends StatefulWidget {
  const BudgetHistory({
    required this.controller,
    required this.overview,
    super.key,
  });

  final MobileConnectionController controller;
  final Map<String, dynamic>? overview;

  @override
  State<BudgetHistory> createState() => _BudgetHistoryState();
}

class _BudgetHistoryState extends State<BudgetHistory> {
  Map<String, dynamic>? _history;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void didUpdateWidget(BudgetHistory oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (!identical(oldWidget.overview, widget.overview)) _load();
  }

  /// Fehlt der Verlauf, etwa bei einem Netzaussetzer, bleibt der letzte stehen.
  Future<void> _load() async {
    final result = await widget.controller.readOnce(
      (api) => api.budgetHistory(),
    );
    if (mounted && result.data != null) setState(() => _history = result.data);
  }

  @override
  Widget build(BuildContext context) => _history == null
      ? const SizedBox.shrink()
      : MonthHistory(
          data: _history!,
          hint: 'Der Verlauf erscheint ab dem zweiten Monat mit Ausgaben.',
          averageNote: ', ohne den laufenden',
        );
}
