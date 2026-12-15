import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/core/design/app_theme.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_connection_controller.dart';
import 'package:kassensturz_mobile/features/rewards/celebration.dart';
import 'package:kassensturz_mobile/features/rewards/rewards_page.dart';
import 'package:material_ui/material_ui.dart';

import 'support/fake_server.dart';

const _capabilities = [...fullCapabilities, 'manage', 'rewards'];

Map<String, dynamic> _rewards({
  List<Map<String, dynamic>> fresh = const [],
  Map<String, dynamic>? challenge,
  bool enabled = true,
}) => {
  'enabled': enabled,
  'new': fresh,
  'months': [
    {
      'key': 'month:2026-11',
      'kind': 'month',
      'title': 'November 2026',
      'detail': '7 von 9 Budgets gehalten',
      'level': 'silver',
    },
  ],
  'badges': [
    {
      'key': 'goal_1',
      'title': 'Erstes Sparziel',
      'hint': 'Erreiche ein Sparziel.',
      'earned_on': '2026-11-15',
    },
    {
      'key': 'no_dispo',
      'title': 'Ohne Dispo',
      'hint': 'Einen Monat ohne Minus.',
      'earned_on': null,
    },
  ],
  'challenge': challenge,
  'suggestions': [
    {
      'category_id': 5,
      'category': 'Lieferdienste',
      'usual_cents': 5000,
      'limit_cents': 3500,
    },
  ],
  'won': 0,
};

const _goal = {
  'key': 'goal:3:5000',
  'kind': 'goal',
  'title': 'Erfundene Tour',
  'detail': 'Sparziel erreicht',
  'level': null,
};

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

Future<void> _pump(WidgetTester tester, Widget home) async {
  await tester.pumpWidget(MaterialApp(theme: AppTheme.light(), home: home));
  await tester.pumpAndSettle();
}

Future<void> _answer(WidgetTester tester) async {
  await tester.runAsync(() => Future<void>.delayed(Duration.zero));
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('a reached goal is celebrated once', (tester) async {
    Map<String, dynamic>? seen;
    final transport = ScriptedTransport((request) {
      if (request.uri.path == '/api/v1/rewards/seen') {
        seen = jsonDecode(request.body!) as Map<String, dynamic>;
        return jsonResponse(200, {'ok': true});
      }
      if (request.uri.path == '/api/v1/rewards') {
        return jsonResponse(
          200,
          _rewards(fresh: seen == null ? const [_goal] : const []),
        );
      }
      return serverAnswer(request, capabilities: _capabilities);
    });
    final controller = (await tester.runAsync(() => _controller(transport)))!;
    addTearDown(controller.dispose);

    await _pump(
      tester,
      RewardsGate(
        controller: controller,
        child: const Scaffold(body: Text('Seite')),
      ),
    );
    expect(find.text('Geschafft!'), findsOneWidget);
    expect(find.text('Erfundene Tour'), findsOneWidget);

    await tester.tap(find.text('Super!'));
    await _answer(tester);
    expect(find.text('Geschafft!'), findsNothing);
    expect(seen, {
      'keys': ['goal:3:5000'],
    });
    await tester.runAsync(controller.loadFinancialData);
    await tester.pumpAndSettle();
    expect(find.text('Geschafft!'), findsNothing);
  });

  testWidgets('the celebration waits until an open sheet is closed', (
    tester,
  ) async {
    var reached = false;
    final transport = ScriptedTransport((request) {
      if (request.uri.path == '/api/v1/rewards') {
        return jsonResponse(
          200,
          _rewards(fresh: reached ? const [_goal] : const []),
        );
      }
      return serverAnswer(request, capabilities: _capabilities);
    });
    final controller = (await tester.runAsync(() => _controller(transport)))!;
    addTearDown(controller.dispose);

    await _pump(
      tester,
      RewardsGate(
        controller: controller,
        child: Scaffold(
          body: Builder(
            builder: (context) => TextButton(
              onPressed: () => showModalBottomSheet<void>(
                context: context,
                builder: (_) => const Text('Formular'),
              ),
              child: const Text('auf'),
            ),
          ),
        ),
      ),
    );
    await tester.tap(find.text('auf'));
    await tester.pumpAndSettle();
    reached = true;
    await tester.runAsync(controller.loadFinancialData);
    await tester.pumpAndSettle();
    expect(find.text('Formular'), findsOneWidget);
    expect(find.text('Geschafft!'), findsNothing);

    Navigator.of(tester.element(find.text('Formular'))).pop();
    await tester.pumpAndSettle();
    expect(find.text('Formular'), findsNothing);
    expect(find.text('Geschafft!'), findsOneWidget);
  });

  testWidgets('a challenge is started from a suggestion and stopped', (
    tester,
  ) async {
    Map<String, dynamic>? started;
    var stopped = 0;
    final transport = ScriptedTransport((request) {
      final path = request.uri.path;
      if (path == '/api/v1/rewards/challenge') {
        if (request.method == 'DELETE') {
          stopped += 1;
        } else {
          started = jsonDecode(request.body!) as Map<String, dynamic>;
        }
        return jsonResponse(200, {'ok': true});
      }
      if (path == '/api/v1/rewards') {
        return jsonResponse(
          200,
          _rewards(
            challenge: started == null || stopped > 0
                ? null
                : {
                    'category_id': 5,
                    'category': 'Lieferdienste',
                    'limit_cents': 3500,
                    'spent_cents': 1000,
                    'start': '2026-12-15',
                    'end': '2026-12-21',
                    'days_left': 7,
                    'result_on': '2026-12-24',
                  },
          ),
        );
      }
      if (path == '/api/v1/categories') {
        return jsonResponse(200, {
          'items': [
            {'id': 5, 'name': 'Lieferdienste', 'kind': 'expense'},
            {'id': 7, 'name': 'Gehalt', 'kind': 'income'},
          ],
        });
      }
      return serverAnswer(request, capabilities: _capabilities);
    });
    final controller = (await tester.runAsync(() => _controller(transport)))!;
    addTearDown(controller.dispose);
    await _pump(tester, RewardsPage(controller: controller));

    expect(find.text('November 2026'), findsOneWidget);
    expect(find.text('Silber'), findsOneWidget);
    expect(find.text('Abzeichen (1 von 2)'), findsOneWidget);

    await tester.tap(find.text('Challenge starten'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Los geht’s'));
    await tester.pumpAndSettle();
    expect(find.text('Wähle eine Kategorie und ein Limit.'), findsOneWidget);
    expect(started, isNull);

    await tester.tap(find.textContaining('Lieferdienste: höchstens'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Los geht’s'));
    await _answer(tester);
    expect(started, {'category_id': 5, 'limit_cents': 3500});
    expect(find.text('Neue Wochen-Challenge'), findsNothing);
    expect(find.textContaining('für 7 Tage'), findsOneWidget);

    await tester.tap(find.text('Challenge beenden'));
    await _answer(tester);
    expect(stopped, 1);
    expect(find.text('Challenge starten'), findsOneWidget);
  });

  testWidgets('switched off, only the switch is left', (tester) async {
    final transport = ScriptedTransport((request) {
      if (request.uri.path == '/api/v1/rewards') {
        return jsonResponse(200, _rewards(enabled: false));
      }
      return serverAnswer(request, capabilities: _capabilities);
    });
    final controller = (await tester.runAsync(() => _controller(transport)))!;
    addTearDown(controller.dispose);
    await _pump(tester, RewardsPage(controller: controller));
    expect(find.text('Wochen-Challenge'), findsNothing);
    final toggle = tester.widget<SwitchListTile>(find.byType(SwitchListTile));
    expect(toggle.value, isFalse);
  });

  testWidgets('older servers are not asked for rewards', (tester) async {
    final transport = ScriptedTransport(
      (request) => serverAnswer(request, capabilities: fullCapabilities),
    );
    final controller = (await tester.runAsync(() => _controller(transport)))!;
    addTearDown(controller.dispose);
    expect(controller.canShowRewards, isFalse);
    expect(controller.rewards, isNull);
    expect(transport.count('GET', '/api/v1/rewards'), 0);
  });
}
