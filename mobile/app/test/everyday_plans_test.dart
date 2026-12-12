import 'dart:convert';

import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/core/design/app_theme.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_connection_controller.dart';
import 'package:kassensturz_mobile/features/dashboard/everyday_page.dart';
import 'package:kassensturz_mobile/features/dashboard/plans.dart';

import 'support/fake_server.dart';

// Nur erfundene Namen und Beträge.
const _caps = [
  ...fullCapabilities,
  'plans',
  'accounts.manage',
  'everyday',
  'hints',
  'plans.edit',
  'transactions.reset',
  'projects.manage',
  'charging.link',
];

var _excluded = false;

ScriptedTransport _server() => ScriptedTransport((request) {
  final path = request.uri.path;
  if (path == '/api/v1/forecast/everyday' ||
      path == '/api/v1/forecast/everyday/payee') {
    if (request.method == 'POST') {
      _excluded = (jsonDecode(request.body!) as Map)['excluded'] == true;
    }
    return jsonResponse(200, {
      'month_cents': 61000,
      'basis': 'months',
      'explain': 'Je Kategorie zählt der mittlere Monat.',
      'months': [
        {'month': '2026-11', 'cents': -62000},
      ],
      'categories': [
        {'name': 'Supermarkt', 'month_cents': 40000},
      ],
      'payees': _excluded
          ? <Object>[]
          : [
              {
                'name': 'Erfundene Sparanlage',
                'count': 3,
                'month_cents': 20000,
                'can_exclude': true,
              },
            ],
      'excluded': _excluded
          ? [
              {'name': 'Erfundene Sparanlage', 'month_cents': 20000},
            ]
          : <Object>[],
    });
  }
  if (path == '/api/v1/hints/dismiss') return jsonResponse(200, {'ok': true});
  if (path == '/api/v1/accounts/7' && request.method == 'PATCH') {
    return jsonResponse(200, {'account': <String, Object>{}});
  }
  if (path == '/api/v1/planned/4/paid') return jsonResponse(200, {'ok': true});
  return serverAnswer(request, capabilities: _caps);
});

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

void main() {
  setUp(() => _excluded = false);

  test('Neue Fähigkeiten schalten die Aktionen frei', () async {
    final c = await _controller(_server());
    expect(c.canShowEveryday, isTrue);
    expect(c.canEditPlans, isTrue);
    expect(c.canResetCategory, isTrue);
    expect(c.canManageProjects, isTrue);
    expect(c.canLinkCharging, isTrue);
    expect(
      planActionLabel('card_out', expense: true),
      'Aus der Prognose nehmen',
    );
    expect(planActionLabel('keep', expense: true), 'So lassen');
  });

  testWidgets('Ein Empfänger wird aus dem Alltag genommen und zurückgeholt', (
    tester,
  ) async {
    final transport = _server();
    final controller = await _controller(transport);
    await _pump(tester, EverydayPage(controller: controller));
    expect(find.text('Supermarkt'), findsOneWidget);
    await tester.tap(find.text('Herausnehmen'));
    await tester.pumpAndSettle();
    expect(find.text('Wieder mitzählen'), findsOneWidget);
    final post = transport.requests.lastWhere((r) => r.method == 'POST');
    expect(jsonDecode(post.body!), {
      'name': 'Erfundene Sparanlage',
      'excluded': true,
    });
    await tester.tap(find.text('Wieder mitzählen'));
    await tester.pumpAndSettle();
    expect(find.text('Herausnehmen'), findsOneWidget);
  });

  testWidgets('Kreditkarten-Hinweis: aus der Prognose oder so lassen', (
    tester,
  ) async {
    final transport = _server();
    final controller = await _controller(transport);
    late BuildContext ctx;
    await _pump(
      tester,
      Scaffold(
        body: Builder(
          builder: (context) {
            ctx = context;
            return const SizedBox();
          },
        ),
      ),
    );
    final alert = {
      'key': 'card-debt:7',
      'actions': ['card_out', 'keep'],
    };
    await runAlertAction(ctx, controller, alert, 'card_out');
    await tester.pumpAndSettle();
    final patch = transport.requests.lastWhere((r) => r.method == 'PATCH');
    expect(patch.uri.path, '/api/v1/accounts/7');
    expect(jsonDecode(patch.body!), {'in_forecast': false});
    await runAlertAction(ctx, controller, alert, 'keep');
    await tester.pumpAndSettle();
    expect(transport.count('POST', '/api/v1/hints/dismiss'), 1);
  });

  testWidgets('Eine geplante Ausgabe wird mit ihrer Abbuchung abgehakt', (
    tester,
  ) async {
    final transport = _server();
    final controller = await _controller(transport);
    await _pump(
      tester,
      Scaffold(
        body: PlansSection(
          controller: controller,
          plans: {
            'planned': [
              {
                'id': 4,
                'label': 'Erfundener Handwerker',
                'cents': 85000,
                'due_date': '2026-12-12',
                'candidates': [
                  {
                    'tx_id': 31,
                    'booking_date': '2026-12-11',
                    'amount_cents': -84000,
                    'counterparty': 'Erfundener Malerbetrieb',
                  },
                ],
              },
            ],
            'expected': <Object>[],
          },
        ),
      ),
    );
    await tester.tap(find.text('Erfundener Handwerker'));
    await tester.pumpAndSettle();
    expect(find.text('Ist es eine dieser Abbuchungen?'), findsOneWidget);
    expect(find.text('Ändern'), findsOneWidget);
    await tester.tap(find.text('Erfundener Malerbetrieb'));
    await tester.pumpAndSettle();
    final paid = transport.requests.lastWhere(
      (r) => r.uri.path == '/api/v1/planned/4/paid',
    );
    expect(jsonDecode(paid.body!), {'tx_id': 31});
  });
}
