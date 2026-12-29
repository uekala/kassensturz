import 'package:material_ui/material_ui.dart';

import 'app_appearance.dart';
import 'klar_tint.dart';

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
    required this.hero,
    required this.income,
  });

  /// Der eine Akzent: Aktionen und Fortschritt.
  final Color brand;
  final Color onBrand;

  /// Hintergrund der Seite und von Karten ohne eigene Farbe.
  final Color surface;
  final Color ink;
  final Color mutedInk;

  /// Hairlines between rows.
  final Color border;

  /// Umrisse von Eingaben und Filterknöpfen.
  final Color fieldBorder;

  /// Tönung hinter Inhalten in Markenfarbe und die Spur von Fortschrittsbalken.
  final Color softBrand;

  /// What needs attention: over budget, errors, lost connection.
  final Color warn;
  final Color softWarn;
  final Color onSoftWarn;

  /// Fläche der Kopfkarte auf der Übersicht; darauf steht immer weiße Schrift.
  final Color hero;

  /// Geld, das hereinkommt. Das Pluszeichen sagt es auch ohne Farbe.
  final Color income;

  static const light = KlarColors(
    brand: Color(0xFF1F4FE0),
    onBrand: Color(0xFFFFFFFF),
    surface: Color(0xFFFFFFFF),
    ink: Color(0xFF101418),
    mutedInk: Color(0xFF4A5560),
    border: Color(0xFFD5DBE3),
    fieldBorder: Color(0xFF9AA3AE),
    softBrand: Color(0xFFE4EAFD),
    warn: Color(0xFFB4470A),
    softWarn: Color(0xFFFBEADF),
    onSoftWarn: Color(0xFF6E2A05),
    hero: Color(0xFF1F4FE0),
    income: Color(0xFF1B6A33),
  );

  static const dark = KlarColors(
    brand: Color(0xFF8FB0FF),
    onBrand: Color(0xFF0B1220),
    surface: Color(0xFF0F1216),
    ink: Color(0xFFF2F4F7),
    mutedInk: Color(0xFFA9B2BD),
    border: Color(0xFF2A313A),
    fieldBorder: Color(0xFF5F6A76),
    softBrand: Color(0xFF1A274D),
    warn: Color(0xFFFF9E63),
    softWarn: Color(0xFF3A2212),
    onSoftWarn: Color(0xFFFFD2B5),
    hero: Color(0xFF1F4FE0),
    income: Color(0xFF8EDDA1),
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
    Color? hero,
    Color? income,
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
      hero: hero ?? this.hero,
      income: income ?? this.income,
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
      hero: Color.lerp(hero, other.hero, t)!,
      income: Color.lerp(income, other.income, t)!,
    );
  }
}

/// Die gestalterische Grundlage von Kassensturz.
///
/// Weiße Seiten mit farbigen Karten: Der Akzent trägt die Aktionen, [KlarTint] gibt
/// Bereichen und Kategorien ihre feste Farbe, Grün heißt Einnahme und Orange markiert,
/// was Aufmerksamkeit braucht.
/// Text ist in Inter gesetzt, Überschriften und große Beträge in Space Grotesk.
abstract final class AppTheme {
  static const textFamily = 'Inter';
  static const displayFamily = 'Space Grotesk';

  /// Zeichen jenseits Westeuropas (zum Beispiel türkische oder polnische Namen).
  static const textFallback = ['Inter Ext'];
  static const displayFallback = ['Space Grotesk Ext', 'Inter', 'Inter Ext'];

  static ThemeData light([AppAccent accent = AppAccent.blue]) =>
      _palette(Brightness.light, accent);

  static ThemeData dark([AppAccent accent = AppAccent.blue]) =>
      _palette(Brightness.dark, accent);

  static ThemeData _palette(Brightness brightness, AppAccent accent) {
    final dark = brightness == Brightness.dark;
    final base = dark ? KlarColors.dark : KlarColors.light;
    final colors = switch ((accent, dark)) {
      (AppAccent.blue, _) => base,
      (AppAccent.teal, false) => base.copyWith(
        brand: const Color(0xFF176454),
        softBrand: const Color(0xFFE0F2EC),
        hero: const Color(0xFF176454),
      ),
      (AppAccent.teal, true) => base.copyWith(
        brand: const Color(0xFF8BDEC6),
        softBrand: const Color(0xFF28453F),
        onBrand: const Color(0xFF16322C),
        hero: const Color(0xFF176454),
      ),
      (AppAccent.violet, false) => base.copyWith(
        brand: const Color(0xFF6443A7),
        softBrand: const Color(0xFFF0E9FB),
        hero: const Color(0xFF6443A7),
      ),
      (AppAccent.violet, true) => base.copyWith(
        brand: const Color(0xFFDCC2FF),
        softBrand: const Color(0xFF443457),
        onBrand: const Color(0xFF2D203D),
        hero: const Color(0xFF6443A7),
      ),
    };
    return _build(brightness, colors);
  }

  static ThemeData _build(Brightness brightness, KlarColors c) {
    final colorScheme =
        ColorScheme.fromSeed(
          seedColor: c.brand,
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

    const radius = 16.0;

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
        headlineSmall: display(28, -0.8),
        titleLarge: text(c.ink, 18, FontWeight.w700, 1.3),
        titleMedium: text(c.ink, 15, FontWeight.w600, 1.35),
        bodyLarge: text(c.ink, 15, FontWeight.w400, 1.45),
        bodyMedium: text(c.mutedInk, 14, FontWeight.w400, 1.45),
        bodySmall: text(c.mutedInk, 12, FontWeight.w400, 1.4),
        labelLarge: text(c.ink, 13, FontWeight.w600, 1.3),
        labelMedium: text(c.mutedInk, 12, FontWeight.w600, 1.3),
      ),
      cardTheme: CardThemeData(
        color: c.surface,
        elevation: 0,
        margin: EdgeInsets.zero,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(radius),
          side: BorderSide(color: c.ink, width: 1.5),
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
          side: BorderSide(color: c.ink, width: 1.5),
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
        style: TextButton.styleFrom(foregroundColor: c.brand),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: c.surface,
        contentPadding: const EdgeInsets.symmetric(
          horizontal: 14,
          vertical: 14,
        ),
        hintStyle: TextStyle(color: c.mutedInk, fontSize: 14),
        labelStyle: TextStyle(color: c.mutedInk, fontSize: 14),
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: BorderSide(color: c.fieldBorder, width: 1.5),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: BorderSide(color: c.fieldBorder, width: 1.5),
        ),
        disabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: BorderSide(color: c.border, width: 1.5),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: BorderSide(color: c.brand, width: 1.5),
        ),
        errorBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: BorderSide(color: c.warn, width: 1.5),
        ),
        focusedErrorBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: BorderSide(color: c.warn, width: 2),
        ),
      ),
      segmentedButtonTheme: SegmentedButtonThemeData(
        style: ButtonStyle(
          backgroundColor: WidgetStateProperty.resolveWith(
            (states) =>
                states.contains(WidgetState.selected) ? c.brand : c.surface,
          ),
          foregroundColor: WidgetStateProperty.resolveWith(
            (states) =>
                states.contains(WidgetState.selected) ? c.onBrand : c.brand,
          ),
          side: WidgetStatePropertyAll(BorderSide(color: c.brand, width: 1.5)),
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
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(20),
          side: BorderSide(color: c.ink, width: 1.5),
        ),
      ),
    );
  }
}
