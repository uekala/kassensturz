import 'privacy.dart';

String formatEuro(double value) {
  if (PrivacyMode.hidden.value) return PrivacyMode.hiddenAmount;
  final parts = value.abs().toStringAsFixed(2).split('.');
  final whole = parts[0].replaceAllMapped(
    RegExp(r'\B(?=(\d{3})+(?!\d))'),
    (_) => '.',
  );
  final sign = value < 0 ? '−' : '';
  return '$sign$whole,${parts[1]} €';
}

String formatSignedEuro(double value) {
  if (PrivacyMode.hidden.value) return PrivacyMode.hiddenAmount;
  final sign = value < 0 ? '−' : '+';
  return '$sign${formatEuro(value.abs())}';
}

String formatDate(DateTime date) {
  final day = date.day.toString().padLeft(2, '0');
  final month = date.month.toString().padLeft(2, '0');
  return '$day.$month.${date.year}';
}

/// Prozent aus Tausendsteln, deutsch und ohne überflüssige Nullen: 15000 → „15“, 3490 → „3,49“.
String formatPercentMilli(int milli) {
  final text = (milli / 1000)
      .toStringAsFixed(3)
      .replaceFirst(RegExp(r'0+$'), '')
      .replaceFirst(RegExp(r'\.$'), '');
  return text.replaceAll('.', ',');
}
