import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/networking/mobile_models.dart';
import 'bank_question_panel.dart';
import 'bank_renew_sheet.dart';

/// Sagt, wie alt die Bankdaten sind, und ruft auf Wunsch ab. Die Seite herunterziehen
/// lädt nur vom Server neu; das hier ist der Weg, die Banken zu fragen.
class SyncStatusCard extends StatelessWidget {
  const SyncStatusCard({required this.controller, super.key});

  final MobileConnectionController controller;

  Future<void> _start(BuildContext context) async {
    final messenger = ScaffoldMessenger.maybeOf(context);
    final message = await controller.startBankSync();
    if (message.isEmpty) return;
    messenger
      ?..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(message)));
  }

  /// Jede Bank mit ihrem letzten Abruf, damit eine hängende auffällt.
  void _showBanks(BuildContext context, ServerSyncStatus status, DateTime now) {
    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      builder: (sheetContext) {
        final klar = KlarColors.of(sheetContext);
        final textTheme = Theme.of(sheetContext).textTheme;
        return SafeArea(
          child: ListView(
            shrinkWrap: true,
            padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
            children: [
              Text('Stand je Bank', style: textTheme.titleLarge),
              const SizedBox(height: 8),
              for (final bank in status.banks)
                Padding(
                  padding: const EdgeInsets.symmetric(vertical: 8),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(bank.name, style: textTheme.titleMedium),
                      const SizedBox(height: 2),
                      Text(
                        bank.lastSync == null
                            ? 'Noch nie abgerufen'
                            : 'Letzter Abruf: '
                                  '${formatMoment(bank.lastSync!, now)}',
                        style: textTheme.bodyMedium,
                      ),
                      if (bank.problem != null)
                        Text(
                          bank.problem!,
                          style: TextStyle(color: klar.warn, fontSize: 13),
                        ),
                    ],
                  ),
                ),
            ],
          ),
        );
      },
    );
  }

  @override
  Widget build(BuildContext context) {
    final status = controller.syncStatus;
    if (status == null || status.sources == 0) return const SizedBox.shrink();
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    final now = controller.now;
    final running = controller.bankSyncRunning || status.running;
    final last = status.lastSync;
    final next = status.nextSync;

    return Container(
      padding: const EdgeInsets.fromLTRB(16, 14, 16, 14),
      decoration: BoxDecoration(
        color: klar.surface,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: klar.border, width: 1.5),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('Bankabruf', style: textTheme.labelMedium),
          const SizedBox(height: 4),
          Text(
            last == null
                ? 'Noch nicht alle Banken abgerufen'
                : 'Stand: ${formatMoment(last, now)}',
            style: textTheme.titleMedium,
          ),
          if (next != null) ...[
            const SizedBox(height: 2),
            Text(
              'Nächster von selbst: ${formatMoment(next, now)}',
              style: textTheme.bodyMedium,
            ),
          ],
          for (final problem in status.problems) ...[
            const SizedBox(height: 6),
            Text(problem, style: TextStyle(color: klar.warn, fontSize: 13)),
          ],
          if (controller.canRenewBanks)
            for (final renewal in status.renewals)
              Align(
                alignment: Alignment.centerLeft,
                child: TextButton(
                  onPressed: () => showBankRenewSheet(
                    context,
                    controller: controller,
                    id: renewal.id,
                    name: renewal.name,
                  ),
                  child: Text('Freigabe für ${renewal.name} erneuern'),
                ),
              ),
          if (status.banks.length > 1)
            Align(
              alignment: Alignment.centerLeft,
              child: TextButton(
                onPressed: () => _showBanks(context, status, now),
                child: const Text('Stand je Bank'),
              ),
            ),
          const SizedBox(height: 12),
          if (controller.bankQuestion != null)
            BankQuestionPanel(
              key: ValueKey(controller.bankQuestion!.qid),
              controller: controller,
              question: controller.bankQuestion!,
            )
          else if (running)
            Row(
              children: [
                const SizedBox(
                  width: 18,
                  height: 18,
                  child: CircularProgressIndicator(strokeWidth: 2),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: Text(
                    'Die Banken werden abgerufen …',
                    style: textTheme.bodyMedium,
                  ),
                ),
              ],
            )
          else if (status.canStart)
            OutlinedButton.icon(
              onPressed: () => _start(context),
              icon: const Icon(Icons.sync_rounded, size: 18),
              label: const Text('Jetzt abrufen'),
            )
          else if (status.waitMinutes > 0)
            Text(
              status.waitMinutes == 1
                  ? 'Erneut abrufen geht in einer Minute. Banken erlauben '
                        'nur wenige Abrufe am Tag.'
                  : 'Erneut abrufen geht in ${status.waitMinutes} Minuten. '
                        'Banken erlauben nur wenige Abrufe am Tag.',
              style: textTheme.bodyMedium,
            )
          else
            Text(
              status.keyMissing
                  ? 'Sobald der Schlüssel da ist, geht der Abruf wieder von '
                        'hier.'
                  : 'Diese Banken lassen sich nur in der Weboberfläche abrufen.',
              style: textTheme.bodyMedium,
            ),
        ],
      ),
    );
  }
}
