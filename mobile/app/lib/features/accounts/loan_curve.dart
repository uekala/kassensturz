import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';

/// Ein Punkt im Verlauf der Restschuld; [planned] ist ein Wert aus dem Plan
/// für die Zukunft, sonst eingetragen oder bis heute geschätzt.
typedef LoanPoint = ({DateTime day, int cents, bool planned});

/// Die Punkte eines Tilgungsplans vom Server: eingetragene Restschulden,
/// die geschätzten Monate seither und das Ende jedes kommenden Jahres.
List<LoanPoint> loanPoints(Map<String, dynamic> plan) {
  final points = <LoanPoint>[];
  void add(Object? list, String key, {required bool planned}) {
    if (list is! List) return;
    for (final item in list.whereType<Map>()) {
      final day = DateTime.tryParse(item['date']?.toString() ?? '');
      final cents = item[key];
      if (day == null || cents is! int) continue;
      points.add((day: day, cents: cents, planned: planned));
    }
  }

  add(plan['history'], 'rest_cents', planned: false);
  add(plan['since_entry'], 'rest_cents', planned: false);
  final years = plan['years'];
  if (years is List) {
    for (final year in years.whereType<Map>()) {
      final value = year['year'];
      final cents = year['rest_cents'];
      if (value is! int || cents is! int) continue;
      points.add((day: DateTime(value, 12, 31), cents: cents, planned: true));
    }
  }
  points.sort((a, b) => a.day.compareTo(b.day));
  // Das Ende des letzten Jahres liegt nach dem tatsächlichen Ende; der Plan
  // zeigt dort schon 0. Doppelte Tage zählen einmal (der spätere gilt).
  final unique = <LoanPoint>[];
  for (final point in points) {
    if (unique.isNotEmpty && unique.last.day == point.day) {
      unique[unique.length - 1] = point;
    } else {
      unique.add(point);
    }
  }
  return unique;
}

/// Restschuld über die Zeit: bisher durchgezogen, der Plan gestrichelt.
class LoanCurve extends StatelessWidget {
  const LoanCurve({required this.points, this.height = 110, super.key});

  final List<LoanPoint> points;
  final double height;

  @override
  Widget build(BuildContext context) {
    if (points.length < 2) return const SizedBox.shrink();
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Semantics(
          label:
              'Verlauf der Restschuld von ${points.first.day.year} bis '
              '${points.last.day.year}',
          child: SizedBox(
            height: height,
            child: CustomPaint(
              painter: _CurvePainter(
                points: points,
                line: klar.accent,
                planned: klar.mutedInk,
                guide: klar.border,
              ),
            ),
          ),
        ),
        const SizedBox(height: 4),
        Row(
          children: [
            Text('${points.first.day.year}', style: textTheme.bodySmall),
            const Spacer(),
            Text('${points.last.day.year}', style: textTheme.bodySmall),
          ],
        ),
      ],
    );
  }
}

class _CurvePainter extends CustomPainter {
  _CurvePainter({
    required this.points,
    required this.line,
    required this.planned,
    required this.guide,
  });

  final List<LoanPoint> points;
  final Color line;
  final Color planned;
  final Color guide;

  @override
  void paint(Canvas canvas, Size size) {
    if (points.length < 2) return;
    final first = points.first.day;
    final span = math.max(1, points.last.day.difference(first).inDays);
    final high = math.max(1, points.map((p) => p.cents).reduce(math.max));
    const inset = 5.0;
    final height = size.height - inset * 2;
    Offset at(LoanPoint p) => Offset(
      p.day.difference(first).inDays / span * size.width,
      inset + height - p.cents / high * height,
    );

    canvas.drawLine(
      Offset(0, inset + height),
      Offset(size.width, inset + height),
      Paint()
        ..color = guide
        ..strokeWidth = 1,
    );
    final solid = Paint()
      ..color = line
      ..style = PaintingStyle.stroke
      ..strokeWidth = 2.4
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round;
    final dashed = Paint()
      ..color = planned
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.8
      ..strokeCap = StrokeCap.round;
    for (var i = 1; i < points.length; i++) {
      final from = at(points[i - 1]);
      final to = at(points[i]);
      if (points[i].planned) {
        _dash(canvas, from, to, dashed);
      } else {
        canvas.drawLine(from, to, solid);
      }
    }
    // Heute: der letzte Punkt, der nicht aus dem Plan kommt.
    final now = points.lastWhere((p) => !p.planned, orElse: () => points.first);
    canvas.drawCircle(at(now), 4, Paint()..color = line);
  }

  void _dash(Canvas canvas, Offset from, Offset to, Paint paint) {
    final length = (to - from).distance;
    if (length == 0) return;
    final direction = (to - from) / length;
    const dash = 5.0;
    const gap = 4.0;
    for (var start = 0.0; start < length; start += dash + gap) {
      final end = math.min(start + dash, length);
      canvas.drawLine(from + direction * start, from + direction * end, paint);
    }
  }

  @override
  bool shouldRepaint(_CurvePainter old) =>
      old.points != points ||
      old.line != line ||
      old.planned != planned ||
      old.guide != guide;
}
