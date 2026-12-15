import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/core/design/app_theme.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_connection_controller.dart';
import 'package:kassensturz_mobile/features/accounts/overdraft_sheet.dart';
import 'package:material_ui/material_ui.dart';

import 'support/fake_server.dart';

// Nur erfundene Banken, Konten und Beträge.
const _edit = [...fullCapabilities, 'accounts.manage', 'accounts.overdraft'];
const _search = [..._edit, 'accounts.overdraft.search'];

Map<String, dynamic> _answer(
  String status, {
  String bank = 'Musterbank',
  List<Map<String, dynamic>> suggestions = const [],
}) => {
  'bank': bank,
  'status': status,
  'suggestions': suggestions,
  'links': const <Map<String, dynamic>>[],
  'search_url': null,
  'notice': 'Hinweis vom Server',
};

void main() {
  final writes = <Object?>[];
  final searches = <Uri>[];

  Future<void> open(
    WidgetTester tester, {
    List<String> capabilities = _search,
    Map<String, dynamic>? answer,
    int? limitCents,
    int? rateMilli,
    String? limitSource,
  }) async {
    writes.clear();
    searches.clear();
    final transport = ScriptedTransport((request) {
      if (request.method == 'PATCH') {
        writes.add(jsonDecode(request.body!));
        return jsonResponse(200, {'account': null});
      }
      if (request.uri.path.endsWith('/overdraft-rate')) {
        searches.add(request.uri);
        return jsonResponse(200, answer ?? _answer('nothing'));
      }
      return serverAnswer(request, capabilities: capabilities);
    });
    final controller = (await tester.runAsync(() async {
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
    }))!;
    addTearDown(controller.dispose);
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light(),
        home: Scaffold(
          body: OverdraftSheet(
            controller: controller,
            accountId: 7,
            limitCents: limitCents,
            rateMilli: rateMilli,
            limitSource: limitSource,
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
  }

  Future<void> press(WidgetTester tester, String label) async {
    await tester.ensureVisible(find.text(label));
    await tester.tap(find.text(label));
    await tester.runAsync(() => Future<void>.delayed(Duration.zero));
    await tester.pumpAndSettle();
  }

  Finder field(String label) => find.widgetWithText(TextField, label);

  testWidgets('limit and rate are saved', (tester) async {
    await open(tester, limitCents: 100000);
    expect(find.text('1000,00'), findsOneWidget);
    await tester.enterText(field('Dispo-Rahmen (leer: keiner)'), '2.000');
    await tester.enterText(field('Dispozins pro Jahr'), '12,5');
    await press(tester, 'Speichern');
    expect(writes, [
      {'overdraft_cents': 200000, 'overdraft_rate_milli': 12500},
    ]);
  });

  testWidgets('only the change is sent, nonsense is refused', (tester) async {
    await open(tester, limitCents: 100000, rateMilli: 11900);
    await tester.enterText(field('Dispozins pro Jahr'), '45');
    await press(tester, 'Speichern');
    expect(writes, isEmpty);
    await tester.enterText(field('Dispozins pro Jahr'), '9,9');
    await press(tester, 'Speichern');
    expect(writes, [
      {'overdraft_rate_milli': 9900},
    ]);
  });

  testWidgets('a found rate fills the field and waits for saving', (
    tester,
  ) async {
    await open(
      tester,
      answer: _answer(
        'found',
        suggestions: [
          {
            'rate_milli': 11900,
            'url': 'https://musterbank.example.com/preise',
            'domain': 'musterbank.example.com',
            'title': 'Preise',
            'quote': 'Dispozins 11,9 %',
            'checked_on': '2026-12-15',
          },
        ],
      ),
    );
    await press(tester, 'Zinssatz suchen');
    expect(searches.single.queryParameters, isEmpty);
    expect(find.widgetWithText(TextField, 'Musterbank'), findsOneWidget);
    await press(tester, 'Übernehmen');
    expect(find.text('11,9'), findsOneWidget);
    expect(writes, isEmpty);
    await press(tester, 'Speichern');
    expect(writes, [
      {'overdraft_rate_milli': 11900},
    ]);
  });

  testWidgets('a missing bank is asked for', (tester) async {
    await open(tester, answer: _answer('bank_missing', bank: ''));
    await press(tester, 'Zinssatz suchen');
    await tester.enterText(field('Bank'), 'Musterbank');
    await press(tester, 'Zinssatz suchen');
    expect(searches.last.queryParameters, {'bank': 'Musterbank'});
  });

  testWidgets('an older server has no search and no source', (tester) async {
    await open(tester, capabilities: _edit);
    expect(find.text('Zinssatz suchen'), findsNothing);
    expect(find.textContaining('Manche Banken liefern'), findsOneWidget);
  });
}
