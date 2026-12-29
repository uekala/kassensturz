import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/formatting.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/widgets/klar_widgets.dart';

/// Vermögen über die letzten Monate als Linie, mit der Veränderung in Worten.
/// Zeigt nichts, bis der Server mindestens zwei Punkte hat.
class NetWorthTrend extends StatefulWidget {
  const NetWorthTrend({required this.controller, super.key});

  final MobileConnectionController controller;

  @override
  State<NetWorthTrend> createState() => _NetWorthTrendState();
}

class _NetWorthTrendState extends State<NetWorthTrend> {
  List<({DateTime day, int cents})> _points = const [];

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final points = await widget.controller.loadNetWorthHistory();
    if (mounted) setState(() => _points = points);
  }

  static const _months = [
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

  @override
  Widget build(BuildContext context) {
    if (_points.length < 2) return const SizedBox.shrink();
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    final first = _points.first;
    final change = _points.last.cents - first.cents;
    final since = 'Ende ${_months[first.day.month - 1]} ${first.day.year}';
    return Padding(
      padding: const EdgeInsets.only(bottom: 22),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const SectionTitle('Verlauf'),
          const SizedBox(height: 10),
          SoftPanel(
            child: Sparkline(
              values: [for (final point in _points) point.cents.toDouble()],
              color: klar.accent,
              height: 90,
            ),
          ),
          const SizedBox(height: 8),
          Text(
            change == 0
                ? 'Unverändert seit $since'
                : '${formatSignedEuro(change / 100)} seit $since',
            style: textTheme.bodyMedium?.copyWith(
              color: change < 0 ? klar.warn : null,
              fontWeight: FontWeight.w600,
            ),
          ),
        ],
      ),
    );
  }
}
