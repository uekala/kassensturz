import 'formatting.dart';
import 'privacy.dart';

/// Landeswährungen für Immobilien im Ausland, wie CURRENCIES in
/// landeswaehrung.py: Name und, wo üblich, das Zeichen statt des Kürzels.
const localCurrencies = <String, ({String name, String symbol})>{
  'TRY': (name: 'Türkische Lira', symbol: '₺'),
  'CHF': (name: 'Schweizer Franken', symbol: 'CHF'),
  'GBP': (name: 'Britisches Pfund', symbol: '£'),
  'USD': (name: 'US-Dollar', symbol: r'$'),
  'PLN': (name: 'Polnischer Złoty', symbol: 'zł'),
  'CZK': (name: 'Tschechische Krone', symbol: 'Kč'),
  'HUF': (name: 'Ungarischer Forint', symbol: 'Ft'),
  'RON': (name: 'Rumänischer Leu', symbol: 'RON'),
  'RSD': (name: 'Serbischer Dinar', symbol: 'RSD'),
  'BAM': (name: 'Konvertible Mark (Bosnien)', symbol: 'KM'),
  'ALL': (name: 'Albanischer Lek', symbol: 'ALL'),
  'MKD': (name: 'Mazedonischer Denar', symbol: 'MKD'),
  'DKK': (name: 'Dänische Krone', symbol: 'DKK'),
  'SEK': (name: 'Schwedische Krone', symbol: 'SEK'),
  'NOK': (name: 'Norwegische Krone', symbol: 'NOK'),
  'ISK': (name: 'Isländische Krone', symbol: 'ISK'),
  'MAD': (name: 'Marokkanischer Dirham', symbol: 'MAD'),
  'TND': (name: 'Tunesischer Dinar', symbol: 'TND'),
  'EGP': (name: 'Ägyptisches Pfund', symbol: 'EGP'),
  'AED': (name: 'VAE-Dirham', symbol: 'AED'),
  'THB': (name: 'Thailändischer Baht', symbol: '฿'),
  'CAD': (name: 'Kanadischer Dollar', symbol: 'CAD'),
  'AUD': (name: 'Australischer Dollar', symbol: 'AUD'),
};

/// Kürzel der Landeswährung aus dem Feld local_value; null heißt nur Euro.
String? localCurrencyOf(Object? localValue) => switch (localValue) {
  {'currency': final String currency} => currency,
  _ => null,
};

/// „≈ 5.012.340 ₺ · Kurs vom 29.12.2026“; null ohne Landeswährung.
String? localValueLine(Object? localValue) {
  final currency = localCurrencyOf(localValue);
  if (currency == null || localValue is! Map) return null;
  final amount = localValue['amount'];
  if (amount is! int) return 'Kurs für $currency fehlt noch';
  if (PrivacyMode.hidden.value) return null;
  final whole = amount.abs().toString().replaceAllMapped(
    RegExp(r'\B(?=(\d{3})+(?!\d))'),
    (_) => '.',
  );
  final day = DateTime.tryParse(localValue['rate_on']?.toString() ?? '');
  return [
    '≈ ${amount < 0 ? '−' : ''}$whole '
        '${localCurrencies[currency]?.symbol ?? currency}',
    if (day != null) 'Kurs vom ${formatDate(day)}',
  ].join(' · ');
}
