import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';

import '../design/app_theme.dart';

/// Eine kleine Beschriftung über einem großen Betrag: das erste Element einer Seite.
class AmountHeadline extends StatelessWidget {
  const AmountHeadline({
    required this.label,
    required this.amount,
    this.note,
    this.size = 44,
    super.key,
  });

  final String label;
  final String amount;
  final String? note;
  final double size;

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: textTheme.bodyMedium),
        const SizedBox(height: 4),
        FittedBox(
          fit: BoxFit.scaleDown,
          alignment: Alignment.centerLeft,
          child: Text(
            amount,
            style: TextStyle(
              fontFamily: AppTheme.displayFamily,
              fontFamilyFallback: AppTheme.displayFallback,
              color: klar.ink,
              fontSize: size,
              height: 1.1,
              fontWeight: FontWeight.w700,
              letterSpacing: -1.6,
            ),
          ),
        ),
        if (note != null) ...[
          const SizedBox(height: 4),
          Text(note!, style: textTheme.bodyMedium),
        ],
      ],
    );
  }
}

/// Ein abgerundeter Fortschrittsbalken. Wird orange, wenn [over] gesetzt ist.
class ThickBar extends StatelessWidget {
  const ThickBar({
    required this.value,
    this.over = false,
    this.height = 6,
    super.key,
  });

  final double value;
  final bool over;

  final double height;

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    return ClipRRect(
      borderRadius: BorderRadius.circular(height / 2),
      child: LinearProgressIndicator(
        value: over ? 1 : value,
        minHeight: height,
        backgroundColor: klar.border,
        valueColor: AlwaysStoppedAnimation(over ? klar.warn : klar.accent),
      ),
    );
  }
}

/// Ein Abschnittstitel mit optionalem Link rechts.
class SectionTitle extends StatelessWidget {
  const SectionTitle(this.title, {this.action, this.onAction, super.key});

  final String title;
  final String? action;
  final VoidCallback? onAction;

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        Expanded(
          child: Text(title, style: Theme.of(context).textTheme.titleLarge),
        ),
        if (action != null)
          TextButton(
            onPressed: onAction,
            style: TextButton.styleFrom(
              minimumSize: const Size(0, 44),
              padding: const EdgeInsets.fromLTRB(12, 0, 4, 0),
              textStyle: Theme.of(context).textTheme.labelLarge,
            ),
            child: Text(action!),
          ),
      ],
    );
  }
}

/// Eine ruhige Karte: hellgrau, ohne Umriss.
class SoftPanel extends StatelessWidget {
  const SoftPanel({
    required this.child,
    this.padding = const EdgeInsets.all(16),
    super.key,
  });

  final Widget child;
  final EdgeInsetsGeometry padding;

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    return Container(
      padding: padding,
      decoration: BoxDecoration(
        color: klar.card,
        borderRadius: BorderRadius.circular(20),
      ),
      child: child,
    );
  }
}

/// Eine Zeile einer Geldliste: Initiale, Name, Detail und Betrag.
class EntryRow extends StatelessWidget {
  const EntryRow({
    required this.title,
    required this.detail,
    required this.amount,
    this.positive = false,
    this.badge,
    this.onTap,
    this.onLongPress,
    this.selected = false,
    this.faded = false,
    this.icon,
    super.key,
  });

  /// Zurückgenommen, etwa für eine Zahlung, die erst noch kommt.
  final bool faded;

  /// Das Symbol der Kategorie; ohne steht dort die Initiale.
  final IconData? icon;

  final String title;
  final String detail;
  final String amount;
  final bool positive;
  final String? badge;
  final VoidCallback? onTap;
  final VoidCallback? onLongPress;

  /// Ausgewählt, etwa zum gemeinsamen Zuordnen: Haken statt Initiale.
  final bool selected;

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    final initial = title.trim().isEmpty
        ? '?'
        : title.trim().substring(0, 1).toUpperCase();
    return InkWell(
      onTap: onTap,
      onLongPress: onLongPress,
      child: ConstrainedBox(
        constraints: const BoxConstraints(minHeight: 60),
        child: Padding(
          padding: EdgeInsets.symmetric(
            vertical: 9,
            horizontal: ListCard.inset(context),
          ),
          child: Row(
            children: [
              Opacity(
                opacity: faded ? 0.5 : 1,
                child: IconTile(
                  icon: selected ? Icons.check_rounded : icon,
                  letter: initial,
                  selected: selected,
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      title,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: textTheme.titleMedium?.copyWith(
                        color: faded ? klar.mutedInk : null,
                      ),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      detail,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                      style: textTheme.bodySmall,
                    ),
                    if (badge != null) ...[
                      const SizedBox(height: 4),
                      Container(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 6,
                          vertical: 1,
                        ),
                        decoration: BoxDecoration(
                          borderRadius: BorderRadius.circular(6),
                          border: Border.all(color: klar.fieldBorder),
                        ),
                        child: Text(
                          badge!,
                          style: TextStyle(
                            color: klar.mutedInk,
                            fontSize: 12,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                      ),
                    ],
                  ],
                ),
              ),
              const SizedBox(width: 10),
              Text(
                amount,
                style: textTheme.titleMedium?.copyWith(
                  color: faded
                      ? klar.mutedInk
                      : positive
                      ? klar.accent
                      : klar.ink,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// Eine kurze Meldung für leere Listen und fehlende Daten.
class QuietMessage extends StatelessWidget {
  const QuietMessage(this.message, {super.key});

  final String message;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 20),
      child: Text(message, style: Theme.of(context).textTheme.bodyMedium),
    );
  }
}

String formatShortDate(String value) {
  final date = DateTime.tryParse(value);
  if (date == null) return value;
  final day = date.day.toString().padLeft(2, '0');
  final month = date.month.toString().padLeft(2, '0');
  return '$day.$month.${date.year}';
}

/// Eine Zeile, die irgendwohin führt: Symbol, Titel, eine Zeile Erklärung.
class LinkTile extends StatelessWidget {
  const LinkTile({
    required this.icon,
    required this.title,
    required this.subtitle,
    required this.onTap,
    super.key,
  });

  final IconData icon;
  final String title;
  final String subtitle;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    return Material(
      color: klar.card,
      clipBehavior: Clip.antiAlias,
      borderRadius: BorderRadius.circular(20),
      child: InkWell(
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 13),
          child: Row(
            children: [
              Icon(icon, color: klar.brand),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(title, style: textTheme.titleMedium),
                    const SizedBox(height: 2),
                    Text(subtitle, style: textTheme.bodySmall),
                  ],
                ),
              ),
              Icon(Icons.chevron_right_rounded, color: klar.mutedInk),
            ],
          ),
        ),
      ),
    );
  }
}

/// Mehrere Zeilen in einer hellgrauen Karte, durch feine Linien getrennt.
class ListCard extends StatelessWidget {
  const ListCard({required this.children, super.key});

  final List<Widget> children;

  /// Ob [context] in einer Karte liegt: Symbolfelder heben sich dort anders ab.
  static bool isAround(BuildContext context) =>
      context.dependOnInheritedWidgetOfExactType<_OnCard>() != null;

  /// Seitlicher Abstand einer Zeile. Auf der Seite selbst rückt sie nicht ein.
  static double inset(BuildContext context) => isAround(context) ? 14 : 0;

  @override
  Widget build(BuildContext context) {
    if (children.isEmpty) return const SizedBox.shrink();
    return Material(
      color: KlarColors.of(context).card,
      borderRadius: BorderRadius.circular(20),
      clipBehavior: Clip.antiAlias,
      child: _OnCard(
        child: Padding(
          padding: const EdgeInsets.symmetric(vertical: 4),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              for (final (index, child) in children.indexed) ...[
                if (index > 0)
                  const Divider(height: 1, indent: 14, endIndent: 14),
                child,
              ],
            ],
          ),
        ),
      ),
    );
  }
}

class _OnCard extends InheritedWidget {
  const _OnCard({required super.child});

  @override
  bool updateShouldNotify(_OnCard oldWidget) => false;
}

/// Das neutrale Feld mit einem Symbol oder einer Initiale vor einer Zeile.
class IconTile extends StatelessWidget {
  const IconTile({this.icon, this.letter, this.selected = false, super.key});

  final IconData? icon;

  /// Steht da, wenn es kein [icon] gibt.
  final String? letter;
  final bool selected;

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final color = selected ? klar.onBrand : klar.ink;
    return Container(
      width: 38,
      height: 38,
      alignment: Alignment.center,
      decoration: BoxDecoration(
        color: selected
            ? klar.brand
            : ListCard.isAround(context)
            ? klar.tile
            : klar.card,
        borderRadius: BorderRadius.circular(12),
      ),
      child: icon != null
          ? Icon(icon, size: 20, color: color)
          : Text(
              letter ?? '',
              style: TextStyle(
                color: color,
                fontSize: 14,
                fontWeight: FontWeight.w600,
              ),
            ),
    );
  }
}

/// Eine Zeile in einer [ListCard]: Symbol, Titel, eine Zeile dazu und rechts ein
/// Betrag. Ein Tipp führt zur Seite dahinter.
class KlarRow extends StatelessWidget {
  const KlarRow({
    required this.title,
    this.icon,
    this.badge,
    this.value,
    this.subtitle,
    this.trailing,
    this.dot,
    this.warn = false,
    this.onTap,
    super.key,
  });

  final String title;
  final IconData? icon;

  /// Steht statt des Symbols vorn, etwa ein Ring für ein Budget.
  final Widget? badge;
  final String? value;
  final String? subtitle;

  /// Steht statt des Betrags rechts, etwa ein Schalter.
  final Widget? trailing;

  /// Farbpunkt vor [subtitle], passend zu einem Abschnitt der Kopfkarte.
  final Color? dot;

  /// Der Betrag in Orange: Schulden oder ein überzogenes Budget.
  final bool warn;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    return InkWell(
      onTap: onTap,
      child: ConstrainedBox(
        constraints: const BoxConstraints(minHeight: 62),
        child: Padding(
          padding: EdgeInsets.symmetric(
            vertical: 10,
            horizontal: ListCard.inset(context),
          ),
          child: Row(
            children: [
              badge ?? IconTile(icon: icon),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      title,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                      style: textTheme.titleMedium,
                    ),
                    if (subtitle case final subtitle?) ...[
                      const SizedBox(height: 2),
                      Row(
                        children: [
                          if (dot case final dot?) ...[
                            Container(
                              width: 7,
                              height: 7,
                              decoration: BoxDecoration(
                                color: dot,
                                shape: BoxShape.circle,
                              ),
                            ),
                            const SizedBox(width: 6),
                          ],
                          Expanded(
                            child: Text(
                              subtitle,
                              maxLines: 3,
                              overflow: TextOverflow.ellipsis,
                              style: textTheme.bodySmall,
                            ),
                          ),
                        ],
                      ),
                    ],
                  ],
                ),
              ),
              const SizedBox(width: 10),
              if (trailing case final trailing?)
                trailing
              else if (value case final value?)
                ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 160),
                  child: FittedBox(
                    fit: BoxFit.scaleDown,
                    child: Text(
                      value,
                      style: textTheme.titleMedium?.copyWith(
                        color: warn ? klar.warn : null,
                      ),
                    ),
                  ),
                )
              else if (onTap != null)
                Icon(Icons.chevron_right_rounded, color: klar.mutedInk),
            ],
          ),
        ),
      ),
    );
  }
}

/// Ein Ring, der zeigt, wie viel eines Budgets verbraucht ist.
class UsageRing extends StatelessWidget {
  const UsageRing({required this.ratio, this.size = 40, super.key});

  /// 0 = nichts, 1 = alles; mehr als 1 heißt überzogen.
  final double ratio;
  final double size;

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final over = ratio > 1;
    final color = over ? klar.warn : klar.accent;
    return SizedBox(
      width: size,
      height: size,
      child: Stack(
        fit: StackFit.expand,
        children: [
          CircularProgressIndicator(
            value: ratio.clamp(0.0, 1.0).toDouble(),
            strokeWidth: 3.5,
            color: color,
            backgroundColor: klar.border,
            strokeCap: StrokeCap.round,
          ),
          Center(
            child: Text(
              '${(ratio * 100).round()} %',
              style: TextStyle(
                fontSize: size < 50 ? 10 : 13,
                fontWeight: FontWeight.w700,
                color: over ? klar.warn : klar.ink,
              ),
            ),
          ),
        ],
      ),
    );
  }
}

/// Ein leiser grauer Knopf für die zweite Reihe.
class SoftButton extends StatelessWidget {
  const SoftButton({
    required this.label,
    required this.onPressed,
    this.icon,
    super.key,
  });

  final String label;
  final IconData? icon;
  final VoidCallback? onPressed;

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final style = FilledButton.styleFrom(
      backgroundColor: klar.softBrand,
      foregroundColor: klar.brand,
      // Sichtbar 40 hoch, antippen lässt er sich auf 48.
      minimumSize: const Size(48, 40),
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
    );
    final text = Text(label);
    return icon == null
        ? FilledButton(onPressed: onPressed, style: style, child: text)
        : FilledButton.icon(
            onPressed: onPressed,
            style: style,
            icon: Icon(icon, size: 18),
            label: text,
          );
  }
}

/// Die schwarze Karte ganz oben auf einer Seite: der wichtigste Betrag, dazu
/// höchstens eine Linie oder ein Balken und zwei Werte.
class HeroCard extends StatelessWidget {
  const HeroCard({
    required this.label,
    required this.amount,
    this.note,
    this.progress,
    this.over = false,
    this.figures = const [],
    this.curve = const [],
    this.parts = const [],
    this.size = 42,
    super.key,
  });

  final String label;
  final String amount;
  final String? note;

  /// 0 bis 1; null blendet den Balken aus.
  final double? progress;

  /// Mehr ausgegeben als da ist: Der Balken ist voll und orange.
  final bool over;

  /// Bezeichnung und Betrag, nebeneinander unten auf der Karte.
  final List<(String, String)> figures;

  /// Ein Verlauf als grüne Linie; er steht statt des Balkens da.
  final List<double> curve;

  /// Anteile und ihre Farben als ein geteilter Balken.
  final List<(int, Color)> parts;
  final double size;

  /// Schrift neben dem Betrag: zurückgenommen, aber gut lesbar.
  static const softWhite = Color(0xFFB4BBC4);
  static const line = Color(0xFF5EEAB5);
  static const overBar = Color(0xFFFF9E63);

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    final small = textTheme.bodySmall?.copyWith(color: softWhite);
    return Container(
      padding: const EdgeInsets.all(20),
      decoration: BoxDecoration(
        gradient: LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [klar.hero, klar.heroEnd],
        ),
        borderRadius: BorderRadius.circular(26),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(label, style: textTheme.bodyMedium?.copyWith(color: softWhite)),
          const SizedBox(height: 4),
          FittedBox(
            fit: BoxFit.scaleDown,
            alignment: Alignment.centerLeft,
            child: Text.rich(
              _amount(),
              style: TextStyle(
                fontFamily: AppTheme.displayFamily,
                fontFamilyFallback: AppTheme.displayFallback,
                color: Colors.white,
                fontSize: size,
                height: 1.1,
                fontWeight: FontWeight.w600,
                letterSpacing: -size / 28,
              ),
            ),
          ),
          if (curve.length > 1) ...[
            const SizedBox(height: 16),
            Sparkline(values: curve, color: line, height: 64),
          ] else if (progress case final value?) ...[
            const SizedBox(height: 18),
            ClipRRect(
              borderRadius: BorderRadius.circular(3),
              child: LinearProgressIndicator(
                value: over ? 1 : value,
                minHeight: 6,
                backgroundColor: const Color(0x26FFFFFF),
                valueColor: AlwaysStoppedAnimation(over ? overBar : line),
              ),
            ),
          ],
          if (parts.isNotEmpty) ...[
            const SizedBox(height: 18),
            Row(
              children: [
                for (final (index, (share, color)) in parts.indexed) ...[
                  if (index > 0) const SizedBox(width: 3),
                  Expanded(
                    flex: share,
                    child: Container(
                      height: 8,
                      decoration: BoxDecoration(
                        color: color,
                        borderRadius: BorderRadius.circular(4),
                      ),
                    ),
                  ),
                ],
              ],
            ),
          ],
          if (figures.isNotEmpty) ...[
            const SizedBox(height: 16),
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                for (final (name, value) in figures)
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(name, style: small),
                        const SizedBox(height: 2),
                        Text(
                          value,
                          style: textTheme.titleMedium?.copyWith(
                            color: Colors.white,
                          ),
                        ),
                      ],
                    ),
                  ),
              ],
            ),
          ],
          if (note case final note?) ...[
            const SizedBox(height: 12),
            Text(note, style: small),
          ],
        ],
      ),
    );
  }

  /// Die Cent kleiner und blasser: Gelesen wird zuerst der volle Betrag.
  TextSpan _amount() {
    final comma = amount.lastIndexOf(',');
    if (comma < 0) return TextSpan(text: amount);
    return TextSpan(
      children: [
        TextSpan(text: amount.substring(0, comma)),
        TextSpan(
          text: amount.substring(comma),
          style: TextStyle(
            color: softWhite,
            fontSize: size * 0.58,
            letterSpacing: -0.4,
          ),
        ),
      ],
    );
  }
}

/// Eine weiche Linie mit auslaufender Fläche darunter, ohne Achsen.
class Sparkline extends StatelessWidget {
  const Sparkline({
    required this.values,
    required this.color,
    this.height = 72,
    super.key,
  });

  final List<double> values;
  final Color color;
  final double height;

  @override
  Widget build(BuildContext context) => SizedBox(
    height: height,
    width: double.infinity,
    child: CustomPaint(painter: _SparklinePainter(values, color)),
  );
}

class _SparklinePainter extends CustomPainter {
  _SparklinePainter(this.values, this.color);

  final List<double> values;
  final Color color;

  @override
  void paint(Canvas canvas, Size size) {
    if (values.length < 2) return;
    final low = values.reduce(math.min);
    final range = math.max(1.0, values.reduce(math.max) - low);
    const inset = 3.0;
    final step = size.width / (values.length - 1);
    Offset at(int index) => Offset(
      index * step,
      size.height -
          inset -
          (values[index] - low) / range * (size.height - inset * 2),
    );
    final path = Path()..moveTo(at(0).dx, at(0).dy);
    for (var index = 1; index < values.length; index++) {
      final from = at(index - 1);
      final to = at(index);
      // Waagerechte Tangenten: weich, ohne über die echten Werte hinauszuschießen.
      final middle = (from.dx + to.dx) / 2;
      path.cubicTo(middle, from.dy, middle, to.dy, to.dx, to.dy);
    }
    final area = Path.from(path)
      ..lineTo(size.width, size.height)
      ..lineTo(0, size.height)
      ..close();
    canvas
      ..drawPath(
        area,
        Paint()
          ..shader = LinearGradient(
            begin: Alignment.topCenter,
            end: Alignment.bottomCenter,
            colors: [color.withValues(alpha: 0.28), color.withValues(alpha: 0)],
          ).createShader(Offset.zero & size),
      )
      ..drawPath(
        path,
        Paint()
          ..color = color
          ..style = PaintingStyle.stroke
          ..strokeWidth = 2
          ..strokeCap = StrokeCap.round
          ..strokeJoin = StrokeJoin.round,
      );
  }

  @override
  bool shouldRepaint(_SparklinePainter old) =>
      old.values != values || old.color != color;
}

/// Ein runder Schnellknopf mit einem Wort darunter.
class QuickAction extends StatelessWidget {
  const QuickAction({
    required this.icon,
    required this.label,
    required this.onTap,
    this.primary = false,
    super.key,
  });

  final IconData icon;
  final String label;

  /// Gefüllt statt grau: höchstens einer je Reihe.
  final bool primary;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    return Semantics(
      button: true,
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(16),
        child: Padding(
          padding: const EdgeInsets.symmetric(vertical: 4),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Container(
                width: 52,
                height: 52,
                decoration: BoxDecoration(
                  color: primary ? klar.brand : klar.softBrand,
                  shape: BoxShape.circle,
                ),
                child: Icon(
                  icon,
                  size: 23,
                  color: primary ? klar.onBrand : klar.ink,
                ),
              ),
              const SizedBox(height: 7),
              FittedBox(
                fit: BoxFit.scaleDown,
                child: Text(
                  label,
                  maxLines: 1,
                  style: TextStyle(
                    color: klar.ink,
                    fontSize: 12,
                    fontWeight: FontWeight.w500,
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
