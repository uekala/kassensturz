import 'package:material_ui/material_ui.dart';

/// Die Farben einer Helligkeit. Widgets lesen sie mit
/// `KlarColors.of(context)`, damit dasselbe Layout hell und dunkel funktioniert.
@immutable
class KlarColors extends ThemeExtension<KlarColors> {
  const KlarColors({
    required this.brand,
    required this.onBrand,
    required this.surface,
    required this.ink,
    required this.mutedInk,
    required this.border,
    required this.fieldBorder,
    required this.softBrand,
    required this.warn,
    required this.softWarn,
    required this.onSoftWarn,
    required this.card,
    required this.tile,
    required this.hero,
    required this.heroEnd,
    required this.accent,
  });

  /// Knöpfe, Symbole und was gerade gewählt ist: Schwarz, im Dunkeln Weiß.
  final Color brand;
  final Color onBrand;

  /// Hintergrund der Seite, von Blättern und Dialogen.
  final Color surface;
  final Color ink;
  final Color mutedInk;

  /// Hairlines between rows.
  final Color border;

  /// Umrisse von Eingaben und Filterknöpfen.
  final Color fieldBorder;

  /// Runde Knöpfe zweiter Reihe und die Spur von Fortschrittsbalken.
  final Color softBrand;

  /// What needs attention: over budget, errors, lost connection.
  final Color warn;
  final Color softWarn;
  final Color onSoftWarn;

  /// Fläche von Listen und Karten auf der Seite.
  final Color card;

  /// Das Feld hinter einem Symbol, wenn es auf einer [card] liegt.
  final Color tile;

  /// Verlauf der Kopfkarte, von oben links nach unten rechts. Darauf steht hell wie
  /// dunkel weiße Schrift.
  final Color hero;
  final Color heroEnd;

  /// Die einzige Farbe neben den Warnungen: Grün für Links, Linien, Fortschritt und
  /// Geld, das hereinkommt.
  final Color accent;

  static const light = KlarColors(
    brand: Color(0xFF0F1216),
    onBrand: Color(0xFFFFFFFF),
    surface: Color(0xFFFFFFFF),
    ink: Color(0xFF0F1216),
    mutedInk: Color(0xFF5F6772),
    border: Color(0xFFE7E9EC),
    fieldBorder: Color(0xFFC4CAD1),
    softBrand: Color(0xFFEBEDF0),
    warn: Color(0xFFB4470A),
    softWarn: Color(0xFFFBEADF),
    onSoftWarn: Color(0xFF6E2A05),
    card: Color(0xFFF6F7F8),
    tile: Color(0xFFFFFFFF),
    hero: Color(0xFF23272E),
    heroEnd: Color(0xFF0E1013),
    accent: Color(0xFF0B7A5E),
  );

  // Die Kopfkarte ist hier heller als die Seite, sonst ginge sie unter.
  static const dark = KlarColors(
    brand: Color(0xFFF2F4F7),
    onBrand: Color(0xFF0F1216),
    surface: Color(0xFF0F1216),
    ink: Color(0xFFF2F4F7),
    mutedInk: Color(0xFFA9B2BD),
    border: Color(0xFF2A3038),
    fieldBorder: Color(0xFF4A535E),
    softBrand: Color(0xFF262C34),
    warn: Color(0xFFFF9E63),
    softWarn: Color(0xFF3A2212),
    onSoftWarn: Color(0xFFFFD2B5),
    card: Color(0xFF181C22),
    tile: Color(0xFF262C34),
    hero: Color(0xFF333A44),
    heroEnd: Color(0xFF1F242B),
    accent: Color(0xFF5ED6AC),
  );

  static KlarColors of(BuildContext context) =>
      Theme.of(context).extension<KlarColors>() ?? light;

  @override
  KlarColors copyWith({
    Color? brand,
    Color? onBrand,
    Color? surface,
    Color? ink,
    Color? mutedInk,
    Color? border,
    Color? fieldBorder,
    Color? softBrand,
    Color? warn,
    Color? softWarn,
    Color? onSoftWarn,
    Color? card,
    Color? tile,
    Color? hero,
    Color? heroEnd,
    Color? accent,
  }) {
    return KlarColors(
      brand: brand ?? this.brand,
      onBrand: onBrand ?? this.onBrand,
      surface: surface ?? this.surface,
      ink: ink ?? this.ink,
      mutedInk: mutedInk ?? this.mutedInk,
      border: border ?? this.border,
      fieldBorder: fieldBorder ?? this.fieldBorder,
      softBrand: softBrand ?? this.softBrand,
      warn: warn ?? this.warn,
      softWarn: softWarn ?? this.softWarn,
      onSoftWarn: onSoftWarn ?? this.onSoftWarn,
      card: card ?? this.card,
      tile: tile ?? this.tile,
      hero: hero ?? this.hero,
      heroEnd: heroEnd ?? this.heroEnd,
      accent: accent ?? this.accent,
    );
  }

  @override
  KlarColors lerp(ThemeExtension<KlarColors>? other, double t) {
    if (other is! KlarColors) return this;
    return KlarColors(
      brand: Color.lerp(brand, other.brand, t)!,
      onBrand: Color.lerp(onBrand, other.onBrand, t)!,
      surface: Color.lerp(surface, other.surface, t)!,
      ink: Color.lerp(ink, other.ink, t)!,
      mutedInk: Color.lerp(mutedInk, other.mutedInk, t)!,
      border: Color.lerp(border, other.border, t)!,
      fieldBorder: Color.lerp(fieldBorder, other.fieldBorder, t)!,
      softBrand: Color.lerp(softBrand, other.softBrand, t)!,
      warn: Color.lerp(warn, other.warn, t)!,
      softWarn: Color.lerp(softWarn, other.softWarn, t)!,
      onSoftWarn: Color.lerp(onSoftWarn, other.onSoftWarn, t)!,
      card: Color.lerp(card, other.card, t)!,
      tile: Color.lerp(tile, other.tile, t)!,
      hero: Color.lerp(hero, other.hero, t)!,
      heroEnd: Color.lerp(heroEnd, other.heroEnd, t)!,
      accent: Color.lerp(accent, other.accent, t)!,
    );
  }
}

/// Die gestalterische Grundlage von Kassensturz.
///
/// Weiße Seiten, hellgraue Listen und je Seite höchstens eine schwarze Kopfkarte.
/// Grün ist die einzige Farbe; Orange markiert, was Aufmerksamkeit braucht.
/// Text ist in Inter gesetzt, Überschriften und große Beträge in Space Grotesk.
abstract final class AppTheme {
  static const textFamily = 'Inter';
  static const displayFamily = 'Space Grotesk';

  /// Zeichen jenseits Westeuropas (zum Beispiel türkische oder polnische Namen).
  static const textFallback = ['Inter Ext'];
  static const displayFallback = ['Space Grotesk Ext', 'Inter', 'Inter Ext'];

  static ThemeData light() => _build(Brightness.light, KlarColors.light);

  static ThemeData dark() => _build(Brightness.dark, KlarColors.dark);

  static ThemeData _build(Brightness brightness, KlarColors c) {
    final colorScheme =
        ColorScheme.fromSeed(
          seedColor: c.accent,
          brightness: brightness,
          surface: c.surface,
        ).copyWith(
          primary: c.brand,
          onPrimary: c.onBrand,
          primaryContainer: c.softBrand,
          onPrimaryContainer: c.brand,
          secondary: c.brand,
          onSecondary: c.onBrand,
          secondaryContainer: c.softBrand,
          onSecondaryContainer: c.brand,
          surface: c.surface,
          onSurface: c.ink,
          surfaceContainerLowest: c.surface,
          surfaceContainerLow: c.surface,
          surfaceContainer: c.surface,
          surfaceContainerHigh: c.softBrand,
          surfaceContainerHighest: c.softBrand,
          onSurfaceVariant: c.mutedInk,
          outline: c.fieldBorder,
          outlineVariant: c.border,
          error: c.warn,
          onError: c.onBrand,
          errorContainer: c.softWarn,
          onErrorContainer: c.onSoftWarn,
        );

    const radius = 20.0;

    TextStyle display(double size, double spacing, {double height = 1.15}) {
      return TextStyle(
        fontFamily: displayFamily,
        fontFamilyFallback: displayFallback,
        color: c.ink,
        fontSize: size,
        height: height,
        fontWeight: FontWeight.w700,
        letterSpacing: spacing,
      );
    }

    TextStyle text(Color color, double size, FontWeight weight, double height) {
      // Ohne eigenen Wert bliebe die Laufweite von Material 3 (0,1 bis 0,5): Fließtext wirkte dann gesperrt,
      // neben den eng gesetzten Beträgen und Überschriften.
      return TextStyle(
        color: color,
        fontSize: size,
        height: height,
        fontWeight: weight,
        letterSpacing: 0,
      );
    }

    return ThemeData(
      useMaterial3: true,
      brightness: brightness,
      colorScheme: colorScheme,
      extensions: [c],
      fontFamily: textFamily,
      fontFamilyFallback: textFallback,
      scaffoldBackgroundColor: c.surface,
      splashFactory: InkSparkle.splashFactory,
      appBarTheme: AppBarTheme(
        backgroundColor: c.surface,
        foregroundColor: c.ink,
        elevation: 0,
        scrolledUnderElevation: 0,
        surfaceTintColor: Colors.transparent,
        centerTitle: false,
        titleSpacing: 20,
        toolbarHeight: 62,
        titleTextStyle: display(22, -0.5),
      ),
      textTheme: TextTheme(
        headlineLarge: display(30, -0.9),
        headlineMedium: display(26, -0.65, height: 1.2),
        headlineSmall: display(24, -0.6),
        titleLarge: text(c.ink, 18, FontWeight.w700, 1.3),
        titleMedium: text(c.ink, 15, FontWeight.w600, 1.35),
        bodyLarge: text(c.ink, 15, FontWeight.w400, 1.45),
        bodyMedium: text(c.mutedInk, 14, FontWeight.w400, 1.45),
        bodySmall: text(c.mutedInk, 12, FontWeight.w400, 1.4),
        labelLarge: text(c.ink, 13, FontWeight.w600, 1.3),
        labelMedium: text(c.mutedInk, 12, FontWeight.w600, 1.3),
      ),
      cardTheme: CardThemeData(
        color: c.card,
        elevation: 0,
        margin: EdgeInsets.zero,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(radius),
        ),
      ),
      dividerTheme: DividerThemeData(color: c.border, thickness: 1, space: 1),
      snackBarTheme: SnackBarThemeData(
        backgroundColor: c.ink,
        contentTextStyle: TextStyle(
          fontFamily: textFamily,
          fontFamilyFallback: textFallback,
          color: c.surface,
          fontSize: 14,
        ),
        behavior: SnackBarBehavior.floating,
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          backgroundColor: c.brand,
          foregroundColor: c.onBrand,
          minimumSize: const Size(48, 48),
          padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 13),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(24),
          ),
          textStyle: const TextStyle(
            fontFamily: textFamily,
            fontFamilyFallback: textFallback,
            fontSize: 14,
            fontWeight: FontWeight.w600,
          ),
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          foregroundColor: c.ink,
          minimumSize: const Size(48, 48),
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
          side: BorderSide(color: c.fieldBorder),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(24),
          ),
          textStyle: const TextStyle(
            fontFamily: textFamily,
            fontFamilyFallback: textFallback,
            fontSize: 14,
            fontWeight: FontWeight.w600,
          ),
        ),
      ),
      textButtonTheme: TextButtonThemeData(
        style: TextButton.styleFrom(foregroundColor: c.accent),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: c.card,
        contentPadding: const EdgeInsets.symmetric(
          horizontal: 14,
          vertical: 14,
        ),
        hintStyle: TextStyle(color: c.mutedInk, fontSize: 14),
        labelStyle: TextStyle(color: c.mutedInk, fontSize: 14),
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: BorderSide(color: c.border),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: BorderSide(color: c.border),
        ),
        disabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: BorderSide(color: c.border),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: BorderSide(color: c.brand, width: 1.5),
        ),
        errorBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: BorderSide(color: c.warn, width: 1.5),
        ),
        focusedErrorBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: BorderSide(color: c.warn, width: 2),
        ),
      ),
      segmentedButtonTheme: SegmentedButtonThemeData(
        style: ButtonStyle(
          backgroundColor: WidgetStateProperty.resolveWith(
            (states) =>
                states.contains(WidgetState.selected) ? c.brand : c.card,
          ),
          foregroundColor: WidgetStateProperty.resolveWith(
            (states) =>
                states.contains(WidgetState.selected) ? c.onBrand : c.mutedInk,
          ),
          side: WidgetStatePropertyAll(BorderSide(color: c.border)),
        ),
      ),
      chipTheme: ChipThemeData(
        backgroundColor: c.softBrand,
        selectedColor: c.brand,
        checkmarkColor: c.onBrand,
        side: BorderSide.none,
        shape: const StadiumBorder(),
        iconTheme: IconThemeData(color: c.brand, size: 18),
        labelStyle: TextStyle(
          fontFamily: textFamily,
          fontFamilyFallback: textFallback,
          fontSize: 13,
          fontWeight: FontWeight.w600,
          letterSpacing: 0,
          color: WidgetStateColor.resolveWith(
            (states) => states.contains(WidgetState.disabled)
                ? c.mutedInk
                : states.contains(WidgetState.selected)
                ? c.onBrand
                : c.ink,
          ),
        ),
      ),
      dialogTheme: DialogThemeData(
        backgroundColor: c.surface,
        surfaceTintColor: Colors.transparent,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(24)),
      ),
    );
  }
}
