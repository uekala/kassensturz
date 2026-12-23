import 'dart:convert';

import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/core/design/app_theme.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_connection_controller.dart';
import 'package:kassensturz_mobile/features/more/admin_page.dart';

import 'support/fake_server.dart';

// Nur erfundene Namen und Beträge.
const _caps = [
  ...fullCapabilities,
  'payee.group',
  'settings',
  'persons',
  'calendar',
  'devices',
  'export',
  'health.check',
];

Future<MobileConnectionController> _controller(
  ScriptedTransport transport,
) async {
  final controller = MobileConnectionController(
    apiClient: MobileApiClient(
      sessionStore: await pairedStore(),
      transport: transport,
      refreshRetryDelay: Duration.zero,
    ),
    readRetryDelay: Duration.zero,
  );
  await controller.restore();
  return controller;
}

Future<void> _pump(WidgetTester tester, Widget page) async {
  tester.view.physicalSize = const Size(900, 2400);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  await tester.pumpWidget(MaterialApp(theme: AppTheme.light(), home: page));
  await tester.pumpAndSettle();
}

Map<String, dynamic> _settings = {
  'profile': {'name': 'Erika Muster', 'street': '', 'city': '', 'email': ''},
  'buffer_cents': 5000,
  'deduct_reserve': false,
  'month_basis': 'salary',
  'month_basis_choice': 'auto',
  'payee_similarity': 90,
};

ScriptedTransport _server({List<String> capabilities = _caps}) =>
    ScriptedTransport((request) {
      final path = request.uri.path;
      if (path == '/api/v1/settings') {
        if (request.method == 'PUT') {
          final body = jsonDecode(request.body!) as Map<String, dynamic>;
          _settings = {
            ..._settings,
            ...body,
            if (body['month_basis'] != null)
              'month_basis_choice': body['month_basis'],
          };
        }
        return jsonResponse(200, _settings);
      }
      if (path == '/api/v1/persons' && request.method == 'GET') {
        return jsonResponse(200, {
          'me': 1,
          'items': [
            {
              'id': 1,
              'name': 'Anna',
              'is_child': 0,
              'share_weight': 1,
              'accounts': 2,
              'devices': 1,
            },
            {
              'id': 2,
              'name': 'Kind',
              'is_child': 1,
              'share_weight': 0,
              'accounts': 1,
              'devices': 0,
            },
          ],
        });
      }
      if (path == '/api/v1/persons' && request.method == 'POST') {
        return jsonResponse(201, {'person': <String, Object>{}});
      }
      if (path == '/api/v1/calendar') {
        final on = request.method == 'POST';
        return jsonResponse(200, {
          'enabled': on,
          'url': on ? 'http://homeassistant.local/api/calendar/x.ics' : null,
          'count': on ? 3 : 0,
          'next': on
              ? [
                  {'date': '2026-12-15', 'summary': 'Miete 800 €'},
                ]
              : <Object>[],
        });
      }
      if (path == '/api/v1/devices') {
        return jsonResponse(200, {
          'items': [
            {
              'id': 'device-1',
              'name': 'Testgerät',
              'created_at': '2026-11-01T10:00:00+00:00',
              'last_used_at': '2026-12-10T10:00:00+00:00',
              'revoked_at': null,
              'this_device': true,
            },
            {
              'id': 'device-2',
              'name': 'Altes Handy',
              'created_at': '2026-10-01T10:00:00+00:00',
              'last_used_at': '2026-11-01T10:00:00+00:00',
              'revoked_at': null,
              'this_device': false,
            },
          ],
        });
      }
      if (path == '/api/v1/devices/device-2' && request.method == 'DELETE') {
        return jsonResponse(200, {'ok': true});
      }
      if (path == '/api/v1/health/details') {
        return jsonResponse(200, {
          'integrity_ok': true,
          'transactions': 120,
          'accounts': 3,
          'backups': {
            'count': 4,
            'newest': 'x.sqlite',
            'age_days': 0,
            'stale': false,
          },
          'external': {
            'configured': true,
            'count': 2,
            'newest': 'kassensturz-sicherung-2026-12-22.ksb',
            'age_days': 1,
            'stale': false,
            'error': null,
          },
        });
      }
      if (path == '/api/v1/health/external-backup') {
        return jsonResponse(200, {
          'ok': true,
          'name': 'kassensturz-sicherung-2026-12-23.ksb',
        });
      }
      if (path == '/api/v1/health/backup-check') {
        return jsonResponse(200, {
          'found': true,
          'ok': true,
          'name': 'kassensturz-erfunden.sqlite',
          'transactions': 118,
          'accounts': 3,
          'live_transactions': 120,
        });
      }
      return serverAnswer(request, capabilities: capabilities);
    });

void main() {
  test('Verwaltung braucht die Fähigkeiten des Servers', () async {
    final old = await _controller(_server(capabilities: fullCapabilities));
    expect(old.canAdminister, isFalse);
    final now = await _controller(_server());
    expect(now.canAdminister, isTrue);
    expect(now.canManagePersons, isTrue);
  });

  test('Nur Pfade der App-Schnittstelle', () async {
    final client = MobileApiClient(
      sessionStore: await pairedStore(),
      transport: _server(),
    );
    expect(() => client.call('GET', '/api/settings'), throwsFormatException);
    expect(() => client.call('GET', '/api/v1/../x'), throwsFormatException);
    expect(() => client.call('TRACE', '/api/v1/me'), throwsFormatException);
  });

  testWidgets('Angaben und Monatsart werden gespeichert', (tester) async {
    final transport = _server();
    final controller = await _controller(transport);
    await _pump(tester, ProfileSettingsPage(controller: controller));
    expect(find.text('Erika Muster'), findsOneWidget);
    expect(find.textContaining('Gerade: Gehaltsmonat'), findsOneWidget);
    await tester.enterText(find.widgetWithText(TextField, '50,00'), '120');
    await tester.tap(find.text('Kalendermonat'));
    await tester.tap(find.text('Speichern'));
    await tester.pumpAndSettle();
    final put = transport.requests.lastWhere((r) => r.method == 'PUT');
    final body = jsonDecode(put.body!) as Map<String, dynamic>;
    expect(body['buffer_cents'], 12000);
    expect(body['month_basis'], 'calendar');
    expect((body['profile'] as Map)['name'], 'Erika Muster');
    expect(find.text('Gespeichert'), findsOneWidget);
  });

  testWidgets('Zweite Sicherung: Stand und Knopf', (tester) async {
    final controller = await _controller(_server());
    await _pump(tester, DataPage(controller: controller));
    expect(find.textContaining('die jüngste von gestern'), findsOneWidget);
    await tester.tap(find.text('Zweite Sicherung schreiben'));
    await tester.pumpAndSettle();
    expect(
      find.text(
        'kassensturz-sicherung-2026-12-23.ksb ist geschrieben und geprüft.',
      ),
      findsOneWidget,
    );
  });

  testWidgets('Personen werden gezeigt und angelegt', (tester) async {
    final transport = _server();
    final controller = await _controller(transport);
    await _pump(tester, PersonsPage(controller: controller));
    expect(find.text('Anna'), findsOneWidget);
    expect(find.text('Kind'), findsWidgets);
    await tester.tap(find.text('Person hinzufügen').last);
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField).first, 'Ben');
    await tester.tap(find.text('Anlegen'));
    await tester.pumpAndSettle();
    final post = transport.requests.lastWhere((r) => r.method == 'POST');
    expect(jsonDecode(post.body!), {
      'name': 'Ben',
      'is_child': false,
      'share_weight': 1,
    });
  });

  testWidgets('Zahlungskalender lässt sich einschalten', (tester) async {
    final controller = await _controller(_server());
    await _pump(tester, CalendarPage(controller: controller));
    await tester.tap(find.text('Kalender-Adresse erstellen'));
    await tester.pumpAndSettle();
    expect(
      find.text('http://homeassistant.local/api/calendar/x.ics'),
      findsOneWidget,
    );
    expect(find.text('Miete 800 €'), findsOneWidget);
  });

  testWidgets('Ein anderes Gerät wird abgemeldet, das eigene nicht', (
    tester,
  ) async {
    final transport = _server();
    final controller = await _controller(transport);
    await _pump(tester, DevicesPage(controller: controller));
    expect(find.text('Dieses Handy'), findsOneWidget);
    expect(find.text('Abmelden'), findsOneWidget);
    await tester.tap(find.text('Abmelden'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Ja'));
    await tester.pumpAndSettle();
    expect(transport.count('DELETE', '/api/v1/devices/device-2'), 1);
  });

  testWidgets('Sicherung wird geprüft', (tester) async {
    final controller = await _controller(_server());
    await _pump(tester, DataPage(controller: controller));
    expect(find.text('in Ordnung'), findsOneWidget);
    await tester.tap(find.text('Jüngste Sicherung prüfen'));
    await tester.pumpAndSettle();
    expect(
      find.textContaining('kassensturz-erfunden.sqlite ist in Ordnung'),
      findsOneWidget,
    );
  });
}
