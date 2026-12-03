import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/core/networking/address_choice.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_pairing_payload.dart';
import 'package:kassensturz_mobile/core/networking/mobile_session.dart';

const external = 'https://kassensturz.example.ts.net';
const internal = 'https://kassensturz.lan:8443';

/// Antwortet nur unter [reachable]; sonst kommt keine Verbindung zustande.
class RoutingTransport implements MobileTransport {
  RoutingTransport(this.reachable);

  final Set<String> reachable;
  final seen = <String>[];

  @override
  Future<MobileHttpResponse> send({
    required String method,
    required Uri uri,
    required Map<String, String> headers,
    String? body,
  }) async {
    seen.add(uri.origin);
    if (!reachable.contains(uri.origin)) {
      throw const MobileNetworkException(
        MobileNetworkFailure.unreachable,
        requestSent: false,
      );
    }
    return MobileHttpResponse(
      statusCode: 200,
      body: jsonEncode({'origin': uri.origin, 'path': uri.path}),
    );
  }

  @override
  void close() {}
}

AddressChoice choiceOn({required bool wifi}) => AddressChoice(
  network: () async => NetworkGuess(wifi: wifi, mobileData: !wifi),
)..use(external: external, internal: internal);

void main() {
  test('im WLAN geht die Anfrage an die interne Adresse', () async {
    final inner = RoutingTransport({external, internal});
    final transport = FailoverMobileTransport(
      inner,
      addresses: choiceOn(wifi: true),
    );
    final response = await transport.send(
      method: 'GET',
      uri: Uri.parse('$external/api/v1/me'),
      headers: const {},
    );
    expect(jsonDecode(response.body)['origin'], internal);
    expect(jsonDecode(response.body)['path'], '/api/v1/me');
  });

  test('ist die interne nicht erreichbar, nimmt sie die externe', () async {
    final inner = RoutingTransport({external});
    final addresses = choiceOn(wifi: true);
    final transport = FailoverMobileTransport(inner, addresses: addresses);
    final response = await transport.send(
      method: 'GET',
      uri: Uri.parse('$external/api/v1/me'),
      headers: const {},
    );
    expect(jsonDecode(response.body)['origin'], external);
    expect(inner.seen, [internal, external]);
    expect(addresses.active, external);
  });

  test('über mobile Daten zuerst die externe', () async {
    final inner = RoutingTransport({external, internal});
    final transport = FailoverMobileTransport(
      inner,
      addresses: choiceOn(wifi: false),
    );
    await transport.send(
      method: 'GET',
      uri: Uri.parse('$external/api/v1/me'),
      headers: const {},
    );
    expect(inner.seen, [external]);
  });

  test(
    'fremde Adressen, etwa beim Prüfen vor dem Koppeln, bleiben unberührt',
    () async {
      final inner = RoutingTransport({'https://anderer.example'});
      final transport = FailoverMobileTransport(
        inner,
        addresses: choiceOn(wifi: true),
      );
      await transport.send(
        method: 'GET',
        uri: Uri.parse('https://anderer.example/api/v1/health'),
        headers: const {},
      );
      expect(inner.seen, ['https://anderer.example']);
    },
  );

  test('der Kopplungscode kann eine interne Adresse enthalten', () {
    final payload = MobilePairingPayload.fromRawValue(
      jsonEncode({
        'type': 'kassensturz-pairing',
        'version': 1,
        'server_url': external,
        'pairing_secret': 'A' * 43,
        'server_url_intern': '$internal/',
      }),
    );
    expect(payload.internalUrl, internal);
  });

  test('die interne Adresse übersteht Speichern und Token-Rotation', () {
    final session = MobileSession(
      serverUrl: external,
      deviceId: 'd1',
      deviceName: 'Handy',
      accessToken: 'a' * 43,
      refreshToken: 'r' * 43,
      accessExpiresAt: DateTime.utc(2026, 12, 3),
      refreshExpiresAt: DateTime.utc(2027, 1, 3),
      internalUrl: internal,
    );
    final stored = MobileSession.fromStoredJson(session.toStoredJson());
    expect(stored.internalUrl, internal);
    final rotated = stored.withRotatedTokens(
      accessToken: 'b' * 43,
      refreshToken: 's' * 43,
      accessExpiresIn: 60,
      refreshExpiresIn: 600,
    );
    expect(rotated.internalUrl, internal);
    expect(rotated.withInternalUrl(null).internalUrl, isNull);
  });
}
