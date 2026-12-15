import 'dart:convert';

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/app/kassensturz_app.dart';
import 'package:kassensturz_mobile/core/design/app_theme.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_connection_controller.dart';
import 'package:kassensturz_mobile/core/notifications/phone_notices.dart';
import 'package:kassensturz_mobile/features/analysis/analysis_page.dart';
import 'package:kassensturz_mobile/features/notices/notices_page.dart';
import 'package:kassensturz_mobile/features/rewards/celebration.dart';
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
          case 'state':
            return {'on': on, 'kinds': kinds};
          case 'setKinds':
            final wanted = (call.arguments as Map)['kinds'] as List;
            kinds = wanted.cast<String>();
          case 'takeTarget':
            final next = target;
            target = null;
            return next;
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
  List<String> kinds = ['bookings', 'hints', 'reviews'];
  String? target;
  final calls = <MethodCall>[];

  Iterable<MethodCall> named(String method) =>
      calls.where((call) => call.method == method);
}

ScriptedTransport _server({
  List<String> capabilities = const [...fullCapabilities, 'notices'],
}) => ScriptedTransport((request) {
  if (request.uri.path == '/api/v1/notices') {
    final body = jsonDecode(request.body!) as Map<String, dynamic>;
    return jsonResponse(200, {
      'enabled': body['enabled'],
      if (body['enabled'] == true) ...{'token': token('n'), 'after': 7},
    });
  }
  return serverAnswer(request, capabilities: capabilities);
});

Future<MobileConnectionController> _controller(
  ScriptedTransport transport,
) async => MobileConnectionController(
  apiClient: MobileApiClient(
    sessionStore: await pairedStore(),
    transport: transport,
    refreshRetryDelay: Duration.zero,
  ),
  readRetryDelay: Duration.zero,
);

/// Merkt sich den einmaligen Hinweis im Speicher.
PhoneNotices _notices({bool supported = true, String? offered}) {
  var value = offered;
  return PhoneNotices(
    supported: supported,
    readOffer: () async => value,
    writeOffer: (next) async => value = next,
  );
}

void _tall(WidgetTester tester) {
  tester.view.physicalSize = const Size(800, 3000);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
}

Future<void> _settle(WidgetTester tester) async {
  await tester.runAsync(() => Future<void>.delayed(Duration.zero));
  await tester.pumpAndSettle();
}

Future<void> _tap(WidgetTester tester, String text) async {
  await tester.tap(find.text(text));
  await _settle(tester);
}

Future<void> _openPage(WidgetTester tester, ScriptedTransport transport) async {
  _tall(tester);
  final controller = await _controller(transport);
  await tester.runAsync(controller.restore);
  addTearDown(controller.dispose);
  await tester.pumpWidget(
    MaterialApp(
      theme: AppTheme.light(),
      home: NoticesPage(controller: controller, notices: _notices()),
    ),
  );
  await _settle(tester);
}

Future<PhoneNotices> _openApp(
  WidgetTester tester, {
  List<String> capabilities = const [...fullCapabilities, 'notices'],
  bool supported = true,
  String? offered,
}) async {
  _tall(tester);
  final notices = _notices(supported: supported, offered: offered);
  await tester.pumpWidget(
    KassensturzApp(
      mobileConnectionController: await _controller(
        _server(capabilities: capabilities),
      ),
      phoneNotices: notices,
    ),
  );
  await _settle(tester);
  return notices;
}

const _ask = 'Soll ich mich melden?';

void main() {
  testWidgets('the phone takes over, chooses and hands back', (tester) async {
    final phone = _Phone(tester);
    final transport = _server();
    await _openPage(tester, transport);
    expect(find.text('Rückblicke'), findsNothing);

    await _tap(tester, 'Kassensturz darf sich melden');
    expect(phone.on, isTrue);
    expect(phone.named('turnOn').single.arguments, {
      'url': 'https://kassensturz.example.ts.net',
      'internal': null,
      'token': token('n'),
      'after': 7,
      'private': false,
    });

    await _tap(tester, 'Rückblicke');
    expect(phone.kinds, ['bookings', 'hints']);
    await _tap(tester, 'Rückblicke');
    expect(phone.kinds, hasLength(3));

    await _tap(tester, 'Kassensturz darf sich melden');
    expect(phone.on, isFalse);
    expect(transport.count('PUT', '/api/v1/notices'), 2);
  });

  testWidgets('without permission nothing changes', (tester) async {
    final phone = _Phone(tester, allowed: false);
    final transport = _server();
    await _openPage(tester, transport);
    await _tap(tester, 'Kassensturz darf sich melden');
    expect(phone.on, isFalse);
    expect(transport.count('PUT', '/api/v1/notices'), 0);
    await _tap(tester, 'Einstellungen');
    expect(phone.named('openSettings'), hasLength(1));
  });

  testWidgets('the overview asks once and accepts a no', (tester) async {
    final phone = _Phone(tester);
    final notices = await _openApp(tester);
    expect(find.text(_ask), findsOneWidget);
    await _tap(tester, 'Nein danke');
    expect(find.text(_ask), findsNothing);
    expect(phone.on, isFalse);
    await notices.loadOffer();
    await _settle(tester);
    expect(find.text(_ask), findsNothing);
  });

  testWidgets('the overview can turn it on directly', (tester) async {
    final phone = _Phone(tester);
    await _openApp(tester);
    await _tap(tester, 'Einschalten');
    expect(phone.on, isTrue);
    expect(find.text(_ask), findsNothing);
  });

  testWidgets('older servers and other phones are not asked', (tester) async {
    _Phone(tester);
    await _openApp(tester, capabilities: fullCapabilities);
    expect(find.text(_ask), findsNothing);
    await tester.pumpWidget(const SizedBox());
    await _openApp(tester, supported: false);
    expect(find.text(_ask), findsNothing);
  });

  testWidgets('a tapped notice opens its page at the start', (tester) async {
    _Phone(tester).target = 'transactions';
    await _openApp(tester, offered: 'done');
    expect(_shownTab(tester), 1);
  });

  testWidgets('a tapped notice opens its page while running', (tester) async {
    final phone = _Phone(tester);
    await _openApp(tester, offered: 'done');
    expect(_shownTab(tester), 0);

    Future<void> arrive(String target) async {
      phone.target = target;
      await tester.binding.defaultBinaryMessenger.handlePlatformMessage(
        PhoneNotices.channel.name,
        const StandardMethodCodec().encodeMethodCall(
          const MethodCall('opened'),
        ),
        (_) {},
      );
      await _settle(tester);
    }

    await arrive('planning');
    expect(_shownTab(tester), 2);
    await arrive('analysis:2026-11');
    expect(find.byType(AnalysisPage), findsOneWidget);
    expect(
      tester.widget<AnalysisPage>(find.byType(AnalysisPage)).month,
      DateTime(2026, 11),
    );
    // Ein unbekanntes Ziel führt zur Übersicht und schließt, was offen war.
    await arrive('etwas-neues');
    expect(find.byType(AnalysisPage), findsNothing);
    expect(_shownTab(tester), 0);
  });
}

int? _shownTab(WidgetTester tester) => tester
    .widget<IndexedStack>(
      find
          .descendant(
            of: find.byType(RewardsGate),
            matching: find.byType(IndexedStack),
          )
          .first,
    )
    .index;
