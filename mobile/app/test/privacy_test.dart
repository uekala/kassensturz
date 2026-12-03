import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/core/formatting.dart';
import 'package:kassensturz_mobile/core/privacy.dart';

void main() {
  tearDown(() => PrivacyMode.hidden.value = false);

  test('amounts are formatted normally until privacy mode is on', () {
    expect(formatEuro(1284.5), '1.284,50 €');
    expect(formatSignedEuro(-12.3), '−12,30 €');
    PrivacyMode.hidden.value = true;
    expect(formatEuro(1284.5), PrivacyMode.hiddenAmount);
    expect(formatSignedEuro(-12.3), PrivacyMode.hiddenAmount);
  });

  test('server sentences lose their amounts only in privacy mode', () {
    const text =
        'Zuletzt 12,99 € statt 9,99 € – 36,00 € mehr im Jahr, −1.250 € Rest.';
    expect(PrivacyMode.mask(text), text);
    PrivacyMode.hidden.value = true;
    expect(
      PrivacyMode.mask(text),
      'Zuletzt ••• € statt ••• € – ••• € mehr im Jahr, ••• € Rest.',
    );
    expect(PrivacyMode.mask('Seit 3 Tagen'), 'Seit 3 Tagen');
  });

  test('the switch is stored and read back', () async {
    String? stored;
    await PrivacyMode.set(true, write: (value) async => stored = value);
    expect(stored, 'on');
    PrivacyMode.hidden.value = false;
    await PrivacyMode.load(read: () async => stored);
    expect(PrivacyMode.hidden.value, isTrue);
    await PrivacyMode.load(read: () async => throw StateError('kaputt'));
    expect(PrivacyMode.hidden.value, isFalse);
  });
}
