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

/// Ein dicker, abgerundeter Fortschrittsbalken. Wird orange, wenn [over] gesetzt ist.
class ThickBar extends StatelessWidget {
  const ThickBar({
    required this.value,
    this.over = false,
    this.height = 10,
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
        backgroundColor: klar.softBrand,
        valueColor: AlwaysStoppedAnimation(over ? klar.warn : klar.brand),
      ),
    );
  }
}

/// Ein Abschnittstitel mit optionaler Textaktion rechts.
class SectionTitle extends StatelessWidget {
  const SectionTitle(this.title, {this.action, this.onAction, super.key});

  final String title;
  final String? action;
  final VoidCallback? onAction;

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    return Row(
      children: [
        Expanded(
          child: Text(title, style: Theme.of(context).textTheme.titleLarge),
        ),
        if (action != null)
          TextButton(
            onPressed: onAction,
            style: TextButton.styleFrom(
              foregroundColor: klar.brand,
              visualDensity: VisualDensity.compact,
              padding: const EdgeInsets.only(left: 8),
            ),
            child: Text(action!),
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
    super.key,
  });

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
          padding: const EdgeInsets.symmetric(vertical: 9),
          child: Row(
            children: [
              Container(
                width: 38,
                height: 38,
                alignment: Alignment.center,
                decoration: BoxDecoration(
                  color: selected || positive ? klar.brand : klar.softBrand,
                  shape: BoxShape.circle,
                ),
                child: selected
                    ? Icon(Icons.check_rounded, size: 20, color: klar.onBrand)
                    : Text(
                        initial,
                        style: TextStyle(
                          color: positive ? klar.onBrand : klar.brand,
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
                            fontSize: 11,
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
                  color: positive ? klar.brand : klar.ink,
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
