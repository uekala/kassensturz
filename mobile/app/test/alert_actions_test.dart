import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/features/dashboard/plans.dart';

void main() {
  test('Hinweis zum Kontostand nennt sein Konto und seine Aktion', () {
    expect(driftAccountOfAlert({'key': 'drift:7:33013'}), 7);
    expect(driftAccountOfAlert({'key': 'drift:7:-500'}), 7);
    expect(driftAccountOfAlert({'key': 'planned-due:3:2026-12-01'}), isNull);
    expect(driftAccountOfAlert({}), isNull);
    expect(
      planActionLabel('reset_drift', expense: true),
      'Abweichung zurücksetzen',
    );
  });
}
