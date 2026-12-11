import 'dart:typed_data';

import 'package:file_picker/file_picker.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/networking/mobile_connection_controller.dart';
import '../../core/widgets/klar_widgets.dart';
import 'konten_import_page.dart';

/// Eine gewählte Datei, nur im Speicher.
class PickedStatement {
  const PickedStatement({required this.name, required this.bytes});

  final String name;
  final Uint8List bytes;
}

typedef StatementPicker = Future<PickedStatement?> Function();

/// Öffnet die Dateiauswahl des Handys. Die Datei wird gelesen und nicht kopiert.
Future<PickedStatement?> pickStatementFile() async {
  // Ohne Filter nach Endung: Bankexporte heißen sehr verschieden, und der
  // Server prüft ohnehin, was er lesen kann.
  final file = await FilePicker.pickFile();
  if (file == null) return null;
  return PickedStatement(name: file.name, bytes: await file.readAsBytes());
}

/// Lässt eine Datei wählen, schickt sie an den Server und zeigt, was daraus
/// wurde. Findet der Server das Konto nicht selbst, fragt die App danach.
Future<void> importStatement(
  BuildContext context,
  MobileConnectionController controller, {
  StatementPicker picker = pickStatementFile,
}) async {
  final PickedStatement? file;
  try {
    file = await picker();
  } on Object {
    if (context.mounted) {
      await _show(context, 'Die Datei ließ sich nicht öffnen.', failed: true);
    }
    return;
  }
  if (file == null || !context.mounted) return;

  var answer = await _send(context, controller, file);
  if (!context.mounted) return;
  var result = answer.result;
  if (result != null && result['status'] == 'choose_account') {
    final accountId = await _chooseAccount(context, controller, result);
    if (accountId == null || !context.mounted) return;
    answer = await _send(context, controller, file, accountId: accountId);
    if (!context.mounted) return;
    result = answer.result;
  }
  if (result == null &&
      controller.canMoveFromFinanzguru &&
      (answer.error ?? '').contains('Finanzguru')) {
    await importWithMapping(context, controller, file: file);
    return;
  }
  if (result == null &&
      controller.canMapImport &&
      (answer.error ?? '').contains('Spalten')) {
    final map = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('Unbekanntes Format'),
        content: const Text(
          'Kassensturz kennt den Aufbau dieser Datei noch nicht. Ordne die '
          'Spalten einmal zu; danach geht derselbe Export direkt.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(dialogContext).pop(false),
            child: const Text('Abbrechen'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(dialogContext).pop(true),
            child: const Text('Spalten zuordnen'),
          ),
        ],
      ),
    );
    if (map == true && context.mounted) {
      await importWithMapping(context, controller, file: file);
    }
    return;
  }
  if (result == null) {
    await _show(
      context,
      answer.error ?? 'Der Import hat nicht geklappt.',
      failed: true,
    );
    return;
  }
  await _show(context, statementSummary(result));
}

/// Zeigt während des Hochladens, dass etwas passiert.
Future<({Map<String, dynamic>? result, String? error})> _send(
  BuildContext context,
  MobileConnectionController controller,
  PickedStatement file, {
  int? accountId,
}) async {
  final navigator = Navigator.of(context, rootNavigator: true);
  showDialog<void>(
    context: context,
    barrierDismissible: false,
    builder: (_) => const PopScope(
      canPop: false,
      child: AlertDialog(
        content: Row(
          children: [
            SizedBox(
              width: 22,
              height: 22,
              child: CircularProgressIndicator(strokeWidth: 2),
            ),
            SizedBox(width: 16),
            Expanded(child: Text('Kassensturz liest die Datei …')),
          ],
        ),
      ),
    ),
  );
  final answer = await controller.importStatement(
    file.name,
    file.bytes,
    accountId: accountId,
  );
  navigator.pop();
  return answer;
}

Future<int?> _chooseAccount(
  BuildContext context,
  MobileConnectionController controller,
  Map<String, dynamic> result,
) {
  final accounts = controller.accounts
      .where((account) => account.type != 'taschengeld')
      .toList();
  final count = result['count'];
  return showDialog<int>(
    context: context,
    builder: (dialogContext) => SimpleDialog(
      title: const Text('Auf welches Konto?'),
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(24, 0, 24, 8),
          child: Text(
            accounts.isEmpty
                ? 'Es gibt noch kein Konto. Lege es zuerst in Kassensturz an.'
                : '${result['format'] ?? 'Datei'} mit $count Buchungen. '
                      'Kassensturz merkt sich die Wahl für dieses Format.',
            style: Theme.of(dialogContext).textTheme.bodyMedium,
          ),
        ),
        for (final account in accounts)
          SimpleDialogOption(
            onPressed: () => Navigator.of(dialogContext).pop(account.id),
            child: Text(account.name),
          ),
      ],
    ),
  );
}

Future<void> _show(
  BuildContext context,
  String message, {
  bool failed = false,
}) {
  return showDialog<void>(
    context: context,
    builder: (dialogContext) => AlertDialog(
      title: Text(failed ? 'Nicht importiert' : 'Importiert'),
      content: Text(message),
      actions: [
        TextButton(
          onPressed: () => Navigator.of(dialogContext).pop(),
          child: const Text('OK'),
        ),
      ],
    ),
  );
}

/// Was der Import gebracht hat, in ganzen Sätzen.
String statementSummary(Map<String, dynamic> result) {
  final added = result['added'] is int ? result['added'] as int : 0;
  if (result['status'] == 'charging') {
    return added == 1
        ? 'Ein neuer Ladevorgang aus Ladecockpit.'
        : '$added neue Ladevorgänge aus Ladecockpit.';
  }
  final skipped = result['skipped'] is int ? result['skipped'] as int : 0;
  final account = result['account'];
  final name = account is Map ? account['name']?.toString() ?? '' : '';
  final first = result['first'];
  final last = result['last'];
  final lines = <String>[
    if (added == 0)
      'Nichts Neues: Alle Buchungen der Datei waren schon da.'
    else if (added == 1)
      'Eine neue Buchung auf „$name“.'
    else
      '$added neue Buchungen auf „$name“.',
    if (added > 0 && skipped > 0)
      skipped == 1 ? 'Eine war schon da.' : '$skipped waren schon da.',
    if (first is String && last is String)
      'Zeitraum: ${formatShortDate(first)} bis ${formatShortDate(last)}.',
    if (result['sum_matches'] == true)
      'Die Summe passt zu den Salden der Abrechnung.',
    if (result['sum_matches'] == false)
      'Achtung: Die Summe passt nicht zu den Salden der Abrechnung. '
          'Vergleiche die Buchungen mit der PDF.',
  ];
  return lines.join('\n');
}
