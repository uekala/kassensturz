import 'dart:convert';
import 'dart:typed_data';

import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_session.dart';
import 'package:kassensturz_mobile/core/networking/mobile_session_store.dart';

String token(String char) => List<String>.filled(43, char).join();

typedef RecordedRequest = ({
  String method,
  Uri uri,
  Map<String, String> headers,
  String? body,
});

typedef RecordedBinaryRequest = ({
  String method,
  Uri uri,
  Map<String, String> headers,
  Uint8List? body,
});

MobileBinaryResponse binaryJson(int status, Map<String, dynamic> body) =>
    MobileBinaryResponse(
      statusCode: status,
      bytes: utf8.encode(jsonEncode(body)),
    );

/// Ein Transport, dessen Antworten je Anfrage berechnet werden. Der Handler darf
/// eine [MobileNetworkException] werfen, um eine abgebrochene Verbindung nachzustellen.
class ScriptedTransport implements MobileTransport, MobileBinaryTransport {
  ScriptedTransport(this.handler, {this.binaryHandler});

  final MobileHttpResponse Function(RecordedRequest request) handler;

  /// Beantwortet Dateianfragen; ohne ihn bekommen sie ein 404.
  final MobileBinaryResponse Function(RecordedBinaryRequest request)?
  binaryHandler;
  final requests = <RecordedRequest>[];
  final binaryRequests = <RecordedBinaryRequest>[];

  @override
  Future<MobileBinaryResponse> sendBinary({
    required String method,
    required Uri uri,
    required Map<String, String> headers,
    required int maximumResponseBytes,
    Uint8List? body,
  }) async {
    final request = (
      method: method,
      uri: uri,
      headers: Map<String, String>.from(headers),
      body: body,
    );
    binaryRequests.add(request);
    final answer = binaryHandler;
    if (answer == null) {
      return MobileBinaryResponse(
        statusCode: 404,
        bytes: utf8.encode(
          '{"error":{"code":"not_found","message":"Unbekannt."}}',
        ),
      );
    }
    return answer(request);
  }

  @override
  Future<MobileHttpResponse> send({
    required String method,
    required Uri uri,
    required Map<String, String> headers,
    String? body,
  }) async {
    final request = (
      method: method,
      uri: uri,
      headers: Map<String, String>.from(headers),
      body: body,
    );
    requests.add(request);
    return handler(request);
  }

  int count(String method, String path) {
    var total = 0;
    for (final request in requests) {
      if (request.method == method && request.uri.path == path) total++;
    }
    return total;
  }

  @override
  void close() {}
}

MobileHttpResponse jsonResponse(int status, Map<String, dynamic> body) =>
    MobileHttpResponse(statusCode: status, body: jsonEncode(body));

MobileHttpResponse errorResponse(int status, String code, String message) =>
    jsonResponse(status, {
      'error': {'code': code, 'message': message},
    });

Map<String, dynamic> tokenResponse({String? access, String? refresh}) => {
  'access_token': access ?? token('a'),
  'access_expires_in': 600,
  'refresh_token': refresh ?? token('r'),
  'refresh_expires_in': 2592000,
  'token_type': 'Bearer',
};

MobileSession testSession() => MobileSession.fromPairResponse(
  serverUrl: 'https://kassensturz.example.ts.net',
  now: DateTime.now().toUtc(),
  response: {
    'device': {'id': 'device-1', 'name': 'Testgerät'},
    ...tokenResponse(),
  },
);

Future<InMemoryMobileSessionStore> pairedStore() async {
  final store = InMemoryMobileSessionStore();
  await store.write(testSession());
  return store;
}

const fullCapabilities = [
  'overview',
  'transactions',
  'accounts',
  'categories',
  'contracts',
  'transactions.write',
  'transactions.search',
  'stats',
  'budgets.write',
  'contracts.write',
  'categories.learn',
  'afford',
  'review',
  'incomes',
];

/// Antwortet wie ein Kassensturz-Server 0.3.0 mit einem Bargeldkonto und einem
/// Bankkonto. [capabilities] lässt sich kürzen, um einen älteren Server nachzuahmen.
MobileHttpResponse serverAnswer(
  RecordedRequest request, {
  List<String> capabilities = fullCapabilities,
  List<Map<String, dynamic>> transactions = const [],
}) {
  final path = request.uri.path;
  if (path == '/api/v1/me') {
    return jsonResponse(200, {
      'device': {'id': 'device-1', 'name': 'Testgerät'},
      'server': {'name': 'Kassensturz', 'version': '0.3.0'},
      'capabilities': capabilities,
    });
  }
  if (path == '/api/v1/overview') {
    return jsonResponse(200, {
      'as_of': '2026-11-10T12:00:00+00:00',
      'accounts': <Object>[],
      'budgets': <Object>[],
      'alerts': <Object>[],
      'forecast': <String, Object>{},
      'month': <String, Object>{},
    });
  }
  if (path == '/api/v1/accounts') {
    return jsonResponse(200, {
      'items': [
        {
          'id': 1,
          'name': 'Bargeld',
          'type': 'cash',
          'balance_cents': 5000,
          'balance_known': true,
          'manual_entries': true,
        },
        {
          'id': 2,
          'name': 'Girokonto',
          'type': 'giro',
          'balance_cents': 120000,
          'balance_known': true,
          'manual_entries': false,
        },
      ],
    });
  }
  if (request.method == 'PUT' && path.startsWith('/api/v1/budgets/')) {
    return jsonResponse(200, {'budget': jsonDecode(request.body ?? '{}')});
  }
  if (path == '/api/v1/afford') {
    final amount = int.parse(request.uri.queryParameters['amount_cents']!);
    return jsonResponse(200, {
      'amount_cents': amount,
      'verdict': amount > 50000 ? 'no' : 'tight',
      'free_before_cents': 50000,
      'free_after_cents': 50000 - amount,
      'per_day_before_cents': 5000,
      'per_day_after_cents': (50000 - amount) ~/ 10,
      'usual_per_day_cents': 3000,
      'days_left': 10,
      'period_end': '2026-11-27',
      'period_label': 'bis zum nächsten Gehalt',
      'low_point_after': {'date': '2026-11-27', 'cents': 12000},
      'below_threshold': true,
    });
  }
  if (path == '/api/v1/categories') {
    return jsonResponse(200, {
      'items': [
        {'id': 5, 'name': 'Wohnen', 'kind': 'expense', 'parent_id': null},
        {
          'id': 6,
          'name': 'Lebensmittel',
          'kind': 'expense',
          'parent_id': 5,
          'budget_cents': 45000,
        },
        {'id': 7, 'name': 'Gehalt', 'kind': 'income', 'parent_id': null},
      ],
    });
  }
  if (path == '/api/v1/stats') {
    final now = DateTime.now();
    final month =
        request.uri.queryParameters['month'] ??
        '${now.year}-${now.month.toString().padLeft(2, '0')}';
    return jsonResponse(200, {
      'review': {
        'label': 'Testmonat',
        'has_data': true,
        'saved_cents': 116200,
        'savings_rate': 0.3586,
        'expense_change_cents': 21000,
        'compared_months': 3,
        'notable': ['Lebensmittel'],
        'why': [
          {
            'name': 'Lebensmittel',
            'cents': 52000,
            'usual_cents': 31000,
            'change_cents': 21000,
            'reasons': [
              {
                'name': 'Neuer Markt',
                'cents': 15000,
                'usual_cents': 0,
                'count': 3,
                'new': true,
              },
              {
                'name': 'Supermarkt',
                'cents': 30000,
                'usual_cents': 24000,
                'count': 1,
                'new': false,
              },
            ],
          },
        ],
      },
      'month': {
        'month': month,
        'income_cents': 324000,
        'expense_cents': 207800,
        'balance_cents': 116200,
      },
      'categories': [
        {
          'category_id': 6,
          'name': 'Lebensmittel',
          'cents': 155850,
          'share': 0.75,
        },
        {'category_id': 9, 'name': 'Freizeit', 'cents': 51950, 'share': 0.25},
      ],
      'history': [
        for (var index = 1; index <= 12; index++)
          {
            'month': '2026-${index.toString().padLeft(2, '0')}',
            'income_cents': 300000 + index * 1000,
            'expense_cents': 200000 + index * 500,
          },
      ],
      'balance_curve': {
        'today': '2026-11-10',
        'low_point': {'date': '2026-11-28', 'cents': -4500},
        'points': [
          for (var day = 1; day <= 10; day++)
            {
              'date': '2026-11-${day.toString().padLeft(2, '0')}',
              'cents': 400000 - day * 9000,
              'forecast': false,
            },
          for (var day = 11; day <= 30; day++)
            {
              'date': '2026-11-$day',
              'cents': 310000 - (day - 10) * 16000,
              'forecast': true,
            },
        ],
      },
    });
  }
  if (path == '/api/v1/contracts' && request.method == 'GET') {
    return jsonResponse(200, {
      'items': [
        {
          'key': 'manual:strom',
          'name': 'Strom',
          'kind': 'expense',
          'interval': 'monatlich',
          'amount_cents': -6500,
          'monthly_cents': -6500,
          'next_due': '2026-12-01',
          'status': 'confirmed',
          'running': true,
          'category_name': 'Wohnen',
          'account_name': 'Girokonto',
          'cancellation_deadline': null,
          'price_change_cents': -300,
          'manual': false,
        },
        {
          'key': 'name:stadt duisburg:in',
          'name': 'Stadt Duisburg',
          'kind': 'income',
          'interval': 'monatlich',
          'amount_cents': 285000,
          'monthly_cents': 285000,
          'next_due': '2026-11-30',
          'status': 'detected',
          'running': true,
          'account_name': 'Girokonto',
          'manual': false,
          'main_income': true,
        },
        {
          'key': 'manual:krefeld',
          'name': 'Stadt Krefeld',
          'kind': 'income',
          'interval': 'monatlich',
          'amount_cents': 74500,
          'monthly_cents': 74500,
          'next_due': '2026-11-30',
          'status': 'confirmed',
          'running': true,
          'manual': true,
          'match_pattern': 'Stadt Krefeld',
          'main_income': false,
        },
      ],
      'main_income': 'name:stadt duisburg:in',
    });
  }
  if (path == '/api/v1/contracts' && request.method == 'POST') {
    return jsonResponse(200, {'contract': <String, Object>{}});
  }
  if (path.startsWith('/api/v1/contracts/') && request.method == 'DELETE') {
    return jsonResponse(200, {'ok': true});
  }
  if (path.startsWith('/api/v1/contracts/') && request.method == 'PATCH') {
    return jsonResponse(200, {'contract': <String, Object>{}});
  }
  if (path.startsWith('/api/v1/contracts/') && path.endsWith('/letter')) {
    final body = jsonDecode(request.body ?? '{}') as Map<String, dynamic>;
    return jsonResponse(200, {
      'subject': 'Kündigung – Erika Muster',
      'body': 'Sehr geehrte Damen und Herren,',
      'letter':
          'Erika Muster\nTestweg 1\n\nKündigung (${body['mode']})\n'
          'Sehr geehrte Damen und Herren,',
      'email': 'kuendigung@example.org',
      'profile_complete': true,
    });
  }
  if (path == '/api/v1/transactions' && request.method == 'GET') {
    return jsonResponse(200, {
      'items': transactions,
      'total': transactions.length,
      'limit': 50,
      'offset': 0,
    });
  }
  if (path == '/api/v1/transactions' && request.method == 'POST') {
    return jsonResponse(201, {
      'created': true,
      'transaction': {'id': 9},
    });
  }
  if (path.startsWith('/api/v1/transactions/')) {
    if (request.method == 'DELETE') return jsonResponse(200, {'ok': true});
    return jsonResponse(200, {
      'learned': true,
      'also_changed': 4,
      'transaction': {'id': 9},
    });
  }
  return errorResponse(404, 'not_found', 'Unbekannt.');
}

Map<String, dynamic> jsonDecodeMap(String body) =>
    Map<String, dynamic>.from(jsonDecode(body) as Map);

/// Ein Speicher, der schon [testSession] enthält.
class InMemoryStoreHandle {
  InMemoryStoreHandle._(this.store);

  final InMemoryMobileSessionStore store;

  static Future<InMemoryStoreHandle> paired() async =>
      InMemoryStoreHandle._(await pairedStore());
}
