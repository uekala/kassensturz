import 'dart:math';

import 'package:material_ui/material_ui.dart';

/// Konfetti, das einmal von oben durchs Bild fällt und dann weg ist. Wer im
/// System Bewegungen verringert hat, sieht keines.
class Confetti extends StatefulWidget {
  const Confetti({super.key});

  @override
  State<Confetti> createState() => _ConfettiState();
}

class _ConfettiState extends State<Confetti>
    with SingleTickerProviderStateMixin {
  late final _fall = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 2800),
  );
  final _pieces = [
    for (var index = 0, random = Random(); index < 90; index++) _Piece(random),
  ];
  bool _started = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_started || MediaQuery.disableAnimationsOf(context)) return;
    _started = true;
    _fall.forward();
  }

  @override
  void dispose() {
    _fall.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => IgnorePointer(
    child: CustomPaint(
      painter: _ConfettiPainter(_pieces, _fall),
      size: Size.infinite,
    ),
  );
}

class _Piece {
  _Piece(Random random)
    : x = random.nextDouble(),
      delay = random.nextDouble() * 0.35,
      sway = 10 + random.nextDouble() * 26,
      turns = 1 + random.nextDouble() * 4,
      size = 6 + random.nextDouble() * 6,
      color = _colors[random.nextInt(_colors.length)];

  static const _colors = [
    Color(0xFF5B8CFF),
    Color(0xFFFFB020),
    Color(0xFF3CC98E),
    Color(0xFFFF6B6B),
    Color(0xFFB78CFF),
  ];

  /// Alles als Anteil oder in Pixeln, einmal gewürfelt.
  final double x;
  final double delay;
  final double sway;
  final double turns;
  final double size;
  final Color color;
}

class _ConfettiPainter extends CustomPainter {
  _ConfettiPainter(this.pieces, this.progress) : super(repaint: progress);

  final List<_Piece> pieces;
  final Animation<double> progress;

  @override
  void paint(Canvas canvas, Size size) {
    if (progress.value == 0 || progress.isCompleted) return;
    for (final piece in pieces) {
      final t = (progress.value - piece.delay) / (1 - piece.delay);
      if (t <= 0) continue;
      // Am Ende verblasst es, statt unten hart zu verschwinden.
      final alpha = t < 0.8 ? 1.0 : (1 - t) / 0.2;
      canvas
        ..save()
        ..translate(
          piece.x * size.width + sin(t * 2 * pi + piece.x * 9) * piece.sway,
          t * (size.height + 40) - 20,
        )
        ..rotate(t * piece.turns * 2 * pi)
        ..drawRect(
          Rect.fromCenter(
            center: Offset.zero,
            width: piece.size,
            height: piece.size * 0.55,
          ),
          Paint()..color = piece.color.withValues(alpha: alpha.clamp(0.0, 1.0)),
        )
        ..restore();
    }
  }

  @override
  bool shouldRepaint(_ConfettiPainter oldDelegate) => false;
}
