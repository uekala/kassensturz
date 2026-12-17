import 'package:material_ui/material_ui.dart';

import '../../core/networking/mobile_connection_controller.dart';

/// Was [assignPayeeCategory] bewirkt hat: bei einem Fehler nur [error], sonst die
/// Zahl der geänderten Buchungen und ein Satz für die Anzeige.
typedef PayeeCategoryResult = ({String? error, int changed, String message});

/// Setzt eine Kategorie für alle Buchungen dieses Empfängers oder Absenders, auch
/// für künftige. Ist ein Teil davon schon fest anders zugeordnet, fragt die App
/// einmal, ob auch er sich ändern soll.
Future<PayeeCategoryResult> assignPayeeCategory(
  BuildContext context,
  MobileConnectionController controller, {
  required int transactionId,
  required int categoryId,
}) async {
  Future<({Map<String, dynamic>? data, String? error})> put(bool overwrite) =>
      controller.request(
        'PUT',
        '/api/v1/transactions/$transactionId/payee-category',
        body: {'category_id': categoryId, 'overwrite': overwrite},
        reload: true,
      );

  final first = await put(false);
  var data = first.data;
  if (first.error != null || data == null) {
    return (
      error: first.error ?? 'Die Antwort des Servers fehlt.',
      changed: 0,
      message: '',
    );
  }
  var changed = _int(data['changed']);
  final kept = _int(data['kept']);
  if (kept > 0 && context.mounted) {
    final overwrite = await _askOverwrite(context, data, kept);
    if (overwrite) {
      final second = await put(true);
      if (second.error != null) {
        return (error: second.error, changed: changed, message: '');
      }
      data = second.data ?? data;
      changed += _int(data['changed']);
    }
  }
  return (error: null, changed: changed, message: _describe(data));
}

Future<bool> _askOverwrite(
  BuildContext context,
  Map<String, dynamic> data,
  int kept,
) async {
  final payee = data['payee'] ?? 'diesem Empfänger';
  final answer = await showDialog<bool>(
    context: context,
    builder: (dialogContext) => AlertDialog(
      title: const Text('Auch diese ändern?'),
      content: Text(
        '${kept == 1 ? 'Eine weitere Buchung von „$payee“ hat' : '$kept weitere Buchungen von „$payee“ haben'} '
        'schon fest eine andere Kategorie, von dir gewählt oder aus '
        'Finanzguru übernommen.',
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.of(dialogContext).pop(false),
          child: const Text('So lassen'),
        ),
        FilledButton(
          onPressed: () => Navigator.of(dialogContext).pop(true),
          child: const Text('Auch ändern'),
        ),
      ],
    ),
  );
  return answer ?? false;
}

String _describe(Map<String, dynamic> data) {
  final category = data['category'] ?? 'Kategorie';
  final payee = data['payee'];
  final count = _int(data['count']);
  if (payee == null) {
    return '$category, nur für diese Buchung: Der Empfänger ist nicht '
        'eindeutig.';
  }
  final rule = data['rule'];
  final text = count == 1
      ? '$category gemerkt für $payee.'
      : '$category für $count Buchungen: $payee.';
  return rule == null
      ? text
      : '$text Künftige folgen weiter deiner Regel „$rule“.';
}

int _int(Object? value) => value is int ? value : 0;
