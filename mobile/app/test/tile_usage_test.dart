import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/core/tile_usage.dart';

void main() {
  test('often opened tiles move to the front, ties keep their place', () {
    expect(
      TileUsage.order(
        ['auswertung', 'leisten', 'vertraege', 'projekte'],
        {'projekte': 3, 'leisten': 1, 'vertraege': 1},
      ),
      ['projekte', 'leisten', 'vertraege', 'auswertung'],
    );
    expect(TileUsage.order(['a', 'b'], const {}), ['a', 'b']);
  });

  test('counts survive a restart and a broken store changes nothing', () async {
    String? stored;
    TileUsage.counts.value = const {};
    await TileUsage.record('steuer', write: (value) async => stored = value);
    await TileUsage.record('steuer', write: (value) async => stored = value);
    TileUsage.counts.value = const {};
    await TileUsage.load(read: () async => stored);
    expect(TileUsage.counts.value, {'steuer': 2});
    await TileUsage.load(read: () async => 'kein json');
    expect(TileUsage.counts.value, isEmpty);
    await TileUsage.load(read: () async => throw StateError('kaputt'));
    expect(TileUsage.counts.value, isEmpty);
  });
}
