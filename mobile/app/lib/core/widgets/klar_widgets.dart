import 'package:material_ui/material_ui.dart';

import '../design/app_theme.dart';
import '../design/klar_tint.dart';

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

/// Ein dicker, abgerundeter Fortschrittsbalken. Wird orange, wenn [over] gesetzt ist.
class ThickBar extends StatelessWidget {
  const ThickBar({
    required this.value,
    this.over = false,
    this.height = 10,
    this.tint,
    super.key,
  });

  final double value;
  final bool over;

  /// Eigene Farbe des Balkens; ohne Angabe die Akzentfarbe.
  final KlarTint? tint;
  final double height;

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    return ClipRRect(
      borderRadius: BorderRadius.circular(height / 2),
      child: LinearProgressIndicator(
        value: over ? 1 : value,
        minHeight: height,
        backgroundColor: tint == null ? klar.softBrand : klar.border,
        valueColor: AlwaysStoppedAnimation(
          over ? klar.warn : tint?.of(context).strong ?? klar.brand,
        ),
      ),
    );
  }
}

/// Ein Abschnittstitel mit optionalem Knopf rechts.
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
          SoftButton(
            label: action!,
            icon: action == 'Anlegen' ? Icons.add_rounded : null,
            onPressed: onAction,
          ),
      ],
    );
  }
}

/// Ein weißer Bereich mit Umriss in Tinte statt getönter Füllung.
class OutlinedPanel extends StatelessWidget {
  const OutlinedPanel({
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
        color: klar.surface,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: klar.border, width: 1.5),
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
    this.look,
    super.key,
  });

  /// Farbe und Symbol der Kategorie statt der Initiale in der Akzentfarbe.
  final CategoryLook? look;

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
    final tint = look?.tint.of(context);
    final iconColor = tint?.strong ?? (positive ? klar.income : klar.brand);
    final initial = title.trim().isEmpty
        ? '?'
        : title.trim().substring(0, 1).toUpperCase();
    return InkWell(
      onTap: onTap,
      onLongPress: onLongPress,
      child: ConstrainedBox(
        constraints: const BoxConstraints(minHeight: 60),
        child: Padding(
          padding: const EdgeInsets.symmetric(vertical: 9),
          child: Row(
            children: [
              Container(
                width: 38,
                height: 38,
                alignment: Alignment.center,
                decoration: BoxDecoration(
                  color: selected
                      ? klar.brand
                      : tint?.soft ??
                            (positive
                                ? KlarTint.green.of(context).soft
                                : klar.softBrand),
                  shape: BoxShape.circle,
                ),
                child: selected
                    ? Icon(Icons.check_rounded, size: 20, color: klar.onBrand)
                    : look?.icon != null
                    ? Icon(look!.icon, size: 20, color: iconColor)
                    : Text(
                        initial,
                        style: TextStyle(
                          color: iconColor,
                          fontSize: 14,
                          fontWeight: FontWeight.w700,
                        ),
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
                      style: textTheme.titleMedium,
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
                          border: Border.all(color: klar.brand),
                        ),
                        child: Text(
                          badge!,
                          style: TextStyle(
                            color: klar.brand,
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
                  color: positive ? klar.income : klar.ink,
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
      color: klar.surface,
      clipBehavior: Clip.antiAlias,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(16),
        side: BorderSide(color: klar.border, width: 1.5),
      ),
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
              Icon(Icons.chevron_right_rounded, color: klar.ink),
            ],
          ),
        ),
      ),
    );
  }
}

/// Eine große Kachel als Einstieg: Symbol, Titel, Betrag und eine Zeile dazu.
/// Ein Tipp führt zur Seite dahinter.
class KlarTile extends StatelessWidget {
  const KlarTile({
    required this.title,
    this.icon,
    this.badge,
    this.value,
    this.subtitle,
    this.warn = false,
    this.tint = KlarTint.blue,
    this.onTap,
    super.key,
  });

  /// Die feste Farbe des Bereichs; [warn] geht vor.
  final KlarTint tint;

  final String title;
  final IconData? icon;

  /// Steht statt des Symbols oben, etwa ein Ring für ein Budget.
  final Widget? badge;
  final String? value;
  final String? subtitle;

  /// Orange statt der Bereichsfarbe: Schulden oder ein überzogenes Budget.
  final bool warn;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    final colors = tint.of(context);
    return Material(
      color: warn ? klar.softWarn : colors.soft,
      clipBehavior: Clip.antiAlias,
      borderRadius: BorderRadius.circular(18),
      child: InkWell(
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.fromLTRB(14, 14, 14, 13),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              ?badge,
              if (badge == null && icon != null)
                Container(
                  width: 36,
                  height: 36,
                  decoration: BoxDecoration(
                    color: warn ? klar.warn : colors.strong,
                    borderRadius: BorderRadius.circular(11),
                  ),
                  child: Icon(
                    icon,
                    size: 20,
                    color: warn ? klar.onBrand : colors.onStrong,
                  ),
                ),
              const SizedBox(height: 10),
              Text(
                title,
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
                style: textTheme.titleSmall?.copyWith(
                  fontWeight: FontWeight.w700,
                ),
              ),
              if (value != null)
                FittedBox(
                  fit: BoxFit.scaleDown,
                  alignment: Alignment.centerLeft,
                  child: Text(
                    value!,
                    maxLines: 1,
                    style: textTheme.titleLarge?.copyWith(
                      fontWeight: FontWeight.w800,
                      color: warn ? klar.onSoftWarn : klar.ink,
                    ),
                  ),
                ),
              if (subtitle != null) ...[
                const SizedBox(height: 2),
                Text(
                  subtitle!,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: textTheme.bodySmall?.copyWith(
                    color: warn ? klar.onSoftWarn : null,
                  ),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

/// Kacheln zu zweit nebeneinander; Kacheln einer Reihe sind gleich hoch.
class TileGrid extends StatelessWidget {
  const TileGrid({required this.children, this.spacing = 10, super.key});

  final List<Widget> children;
  final double spacing;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        for (var index = 0; index < children.length; index += 2) ...[
          if (index > 0) SizedBox(height: spacing),
          IntrinsicHeight(
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Expanded(child: children[index]),
                SizedBox(width: spacing),
                Expanded(
                  child: index + 1 < children.length
                      ? children[index + 1]
                      : const SizedBox.shrink(),
                ),
              ],
            ),
          ),
        ],
      ],
    );
  }
}

/// Ein Ring, der zeigt, wie viel eines Budgets verbraucht ist.
class UsageRing extends StatelessWidget {
  const UsageRing({required this.ratio, this.size = 46, this.tint, super.key});

  /// Eigene Farbe des Rings; ohne Angabe die Akzentfarbe.
  final KlarTint? tint;

  /// 0 = nichts, 1 = alles; mehr als 1 heißt überzogen.
  final double ratio;
  final double size;

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final over = ratio > 1;
    final color = over ? klar.warn : tint?.of(context).strong ?? klar.brand;
    return SizedBox(
      width: size,
      height: size,
      child: Stack(
        fit: StackFit.expand,
        children: [
          CircularProgressIndicator(
            value: ratio.clamp(0.0, 1.0).toDouble(),
            strokeWidth: 5,
            color: color,
            backgroundColor: klar.surface,
            strokeCap: StrokeCap.round,
          ),
          Center(
            child: Text(
              '${(ratio * 100).round()} %',
              style: TextStyle(
                fontSize: size < 50 ? 11 : 13,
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

/// Ein getönter Knopf für die zweite Reihe: gut zu sehen, ohne dem Hauptknopf der
/// Seite die Schau zu stehlen.
class SoftButton extends StatelessWidget {
  const SoftButton({
    required this.label,
    required this.onPressed,
    this.icon,
    this.tint,
    super.key,
  });

  final String label;
  final IconData? icon;

  /// Ohne Angabe die Akzentfarbe.
  final KlarTint? tint;
  final VoidCallback? onPressed;

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final colors = tint?.of(context);
    final style = FilledButton.styleFrom(
      backgroundColor: colors?.soft ?? klar.softBrand,
      foregroundColor: colors?.strong ?? klar.brand,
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

/// Die farbige Karte ganz oben auf einer Seite: der wichtigste Betrag, wahlweise ein
/// Balken und ein paar Werte dazu.
class HeroCard extends StatelessWidget {
  const HeroCard({
    required this.label,
    required this.amount,
    this.note,
    this.progress,
    this.over = false,
    this.figures = const [],
    this.tint,
    this.size = 42,
    super.key,
  });

  final String label;
  final String amount;
  final String? note;

  /// 0 bis 1; null blendet den Balken aus.
  final double? progress;

  /// Mehr ausgegeben als da ist: Der Balken ist voll und gelb.
  final bool over;

  /// Bezeichnung und Betrag, nebeneinander unter dem Balken.
  final List<(String, String)> figures;

  /// Ohne Angabe die Akzentfarbe.
  final KlarTint? tint;
  final double size;

  /// Schrift neben dem Betrag: etwas zurückgenommen, aber gut lesbar.
  static const softWhite = Color(0xE6FFFFFF);
  static const overBar = Color(0xFFFFCB45);

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final small = textTheme.bodySmall?.copyWith(color: softWhite);
    return Container(
      padding: const EdgeInsets.fromLTRB(18, 16, 18, 16),
      decoration: BoxDecoration(
        color: tint?.of(context).hero ?? KlarColors.of(context).hero,
        borderRadius: BorderRadius.circular(22),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(label, style: textTheme.bodyMedium?.copyWith(color: softWhite)),
          const SizedBox(height: 4),
          FittedBox(
            fit: BoxFit.scaleDown,
            alignment: Alignment.centerLeft,
            child: Text(
              amount,
              style: TextStyle(
                fontFamily: AppTheme.displayFamily,
                fontFamilyFallback: AppTheme.displayFallback,
                color: Colors.white,
                fontSize: size,
                height: 1.1,
                fontWeight: FontWeight.w700,
                letterSpacing: -1.4,
              ),
            ),
          ),
          if (progress case final value?) ...[
            const SizedBox(height: 14),
            ClipRRect(
              borderRadius: BorderRadius.circular(6),
              child: LinearProgressIndicator(
                value: over ? 1 : value,
                minHeight: 12,
                backgroundColor: const Color(0x40FFFFFF),
                valueColor: AlwaysStoppedAnimation(
                  over ? overBar : Colors.white,
                ),
              ),
            ),
          ],
          if (figures.isNotEmpty) ...[
            const SizedBox(height: 12),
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
            const SizedBox(height: 10),
            Text(note, style: small),
          ],
        ],
      ),
    );
  }
}

/// Ein Schnellknopf: farbiges Symbol, ein Wort darunter.
class QuickAction extends StatelessWidget {
  const QuickAction({
    required this.icon,
    required this.label,
    required this.tint,
    required this.onTap,
    super.key,
  });

  final IconData icon;
  final String label;
  final KlarTint tint;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final colors = tint.of(context);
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
                width: 54,
                height: 54,
                decoration: BoxDecoration(
                  color: colors.strong,
                  borderRadius: BorderRadius.circular(18),
                ),
                child: Icon(icon, size: 26, color: colors.onStrong),
              ),
              const SizedBox(height: 6),
              FittedBox(
                fit: BoxFit.scaleDown,
                child: Text(
                  label,
                  maxLines: 1,
                  style: TextStyle(
                    color: klar.ink,
                    fontSize: 12,
                    fontWeight: FontWeight.w600,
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
