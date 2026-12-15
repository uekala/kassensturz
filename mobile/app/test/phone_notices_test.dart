import 'dart:convert';

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/core/design/app_theme.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_connection_controller.dart';
import 'package:kassensturz_mobile/core/notifications/phone_notices.dart';
import 'package:kassensturz_mobile/features/more/more_page.dart';
import 'package:material_ui/material_ui.dart';

import 'support/fake_server.dart';

/// Die Android-Seite, nachgestellt.
class _Phone {
  _Phone(WidgetTester tester, {this.allowed = true}) {
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
      PhoneNotices.channel,
      (call) async {
        calls.add(call);
        switch (call.method) {
          case 'isOn':
            return on;
          case 'askPermission':
            return allowed;
          case 'turnOn':
            on = true;
          case 'turnOff':
            on = false;
        }
        return null;
      },
    );
    addTearDown(
      () => tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
        PhoneNotices.channel,
        null,
      ),
    );
  }

  final bool allowed;
  bool on = false;
  final calls = <MethodCall>[];

  Iterable<MethodCall> named(String method) =>
      calls.where((call) => call.method == method);
}

Future<ScriptedTransport> _open(
  WidgetTester tester, {
  List<String> capabilities = const [...fullCapabilities, 'notices'],
  bool supported = true,
}) async {
  tester.view.physicalSize = const Size(800, 3000);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  final transport = ScriptedTransport((request) {
    if (request.uri.path == '/api/v1/notices') {
      final body = jsonDecode(request.body!) as Map<String, dynamic>;
      return jsonResponse(200, {
        'enabled': body['enabled'],
        if (body['enabled'] == true) ...{'token': token('n'), 'after': 7},
      });
    }
    return serverAnswer(request, capabilities: capabilities);
  });
  final controller = MobileConnectionController(
    apiClient: MobileApiClient(
      sessionStore: await pairedStore(),
      transport: transport,
      refreshRetryDelay: Duration.zero,
    ),
    readRetryDelay: Duration.zero,
  );
  await tester.runAsync(controller.restore);
  addTearDown(controller.dispose);
  await tester.pumpWidget(
    MaterialApp(
      theme: AppTheme.light(),
      home: Scaffold(
        body: MorePage(
          controller: controller,
          notices: PhoneNotices(supported: supported),
        ),
      ),
    ),
  );
  await tester.pumpAndSettle();
  return transport;
}

Future<void> _toggle(WidgetTester tester) async {
  await tester.tap(find.text('Benachrichtigungen'));
  await tester.runAsync(() => Future<void>.delayed(Duration.zero));
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('the phone takes over and hands back', (tester) async {
    final phone = _Phone(tester);
    final transport = await _open(tester);
    expect(
      find.text('Neue Buchungen und Hinweise direkt aufs Handy'),
      findsOneWidget,
    );

    await _toggle(tester);
    expect(phone.on, isTrue);
    expect(phone.named('turnOn').single.arguments, {
      'url': 'https://kassensturz.example.ts.net',
      'internal': null,
      'token': token('n'),
      'after': 7,
      'private': false,
    });
    expect(
      find.text('Kommen von dieser App statt aus Home Assistant'),
      findsOneWidget,
    );

    await _toggle(tester);
    expect(phone.on, isFalse);
    expect(transport.count('PUT', '/api/v1/notices'), 2);
  });

  testWidgets('without permission nothing changes', (tester) async {
    final phone = _Phone(tester, allowed: false);
    final transport = await _open(tester);
    await _toggle(tester);
    expect(phone.on, isFalse);
    expect(transport.count('PUT', '/api/v1/notices'), 0);
    await tester.tap(find.text('Einstellungen'));
    await tester.pumpAndSettle();
    expect(phone.named('openSettings'), hasLength(1));
  });

  testWidgets('older servers and other phones show no switch', (tester) async {
    _Phone(tester);
    await _open(tester, capabilities: fullCapabilities);
    expect(find.text('Benachrichtigungen'), findsNothing);
    await tester.pumpWidget(const SizedBox());
    await _open(tester, supported: false);
    expect(find.text('Benachrichtigungen'), findsNothing);
  });
}
