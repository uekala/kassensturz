import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/networking/mobile_models.dart';
import 'bank_question_panel.dart';
import 'bank_renew_sheet.dart';

/// Textknöpfe in der Karte beginnen an derselben Kante wie die Texte darüber, statt um ihren Innenabstand eingerückt.
final _flushLeft = TextButton.styleFrom(
  padding: EdgeInsets.zero,
  minimumSize: const Size(0, 44),
  alignment: Alignment.centerLeft,
);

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
    if (status == null) return const SizedBox.shrink();
    final prices = status.priceCount > 0 && controller.canEditHoldings;
    if (status.sources == 0 && !prices) return const SizedBox.shrink();
    final klar = KlarColors.of(context);
    final now = controller.now;
    final running = controller.bankSyncRunning || status.running;
    final last = status.lastSync;
    final question = controller.bankQuestion;
    final pricesAt = status.pricesAt;
    final startable =
        status.sources > 0 && question == null && !running && status.canStart;

    final bankHead = _Head(
      label: 'Bankabruf',
      text: last == null
          ? 'Noch nicht alle Banken abgerufen'
          : formatMoment(last, now),
    );
    final pricesHead = _Head(
      label: 'Kurse',
      text: pricesAt == null
          ? 'Noch nicht abgerufen'
          : formatMoment(pricesAt, now),
    );
    final pricesButton = _PricesButton(controller: controller);
    final bankButton = startable
        ? OutlinedButton.icon(
            onPressed: () => _start(context),
            icon: const Icon(Icons.sync_rounded, size: 18),
            label: const Text('Jetzt abrufen'),
          )
        : null;
    final bankDetails = _bankDetails(
      context,
      status,
      running: running,
      startable: startable,
    );

    return Container(
      padding: const EdgeInsets.fromLTRB(16, 14, 16, 14),
      decoration: BoxDecoration(
        color: klar.surface,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: klar.border, width: 1.5),
      ),
      child: LayoutBuilder(
        builder: (context, box) {
          // Ein Knopf braucht rund 60 Punkte und die Schrift darin; passen zwei
          // nicht nebeneinander, stehen die Abschnitte untereinander.
          final button = 60 + MediaQuery.textScalerOf(context).scale(96);
          final columns =
              status.sources > 0 && prices && box.maxWidth >= 2 * button + 8;
          return Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: columns
                ? [
                    _TwoColumns(left: bankHead, right: pricesHead),
                    const SizedBox(height: 12),
                    _TwoColumns(left: bankButton, right: pricesButton),
                    const SizedBox(height: 12),
                    bankDetails,
                  ]
                : [
                    if (status.sources > 0) ...[
                      bankHead,
                      const SizedBox(height: 12),
                      if (bankButton != null) ...[
                        bankButton,
                        const SizedBox(height: 12),
                      ],
                      bankDetails,
                    ],
                    if (prices) ...[
                      if (status.sources > 0) const SizedBox(height: 16),
                      pricesHead,
                      const SizedBox(height: 12),
                      pricesButton,
                    ],
                  ],
          );
        },
      ),
    );
  }

  /// Was nur die Banken betrifft, über die ganze Breite: nächster Abruf, Probleme,
  /// Freigaben, Stand je Bank und statt des Knopfs Rückfrage, Lauf oder Wartezeit.
  Widget _bankDetails(
    BuildContext context,
    ServerSyncStatus status, {
    required bool running,
    required bool startable,
  }) {
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    final now = controller.now;
    final next = status.nextSync;
    final question = controller.bankQuestion;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        if (next != null)
          Text(
            'Nächster von selbst: ${formatMoment(next, now)}',
            style: textTheme.bodyMedium,
          ),
        for (final problem in status.problems) ...[
          const SizedBox(height: 6),
          Text(problem, style: TextStyle(color: klar.warn, fontSize: 13)),
        ],
        if (controller.canRenewBanks)
          for (final renewal in status.renewals)
            Align(
              alignment: Alignment.centerLeft,
              child: TextButton(
                style: _flushLeft,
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
              style: _flushLeft,
              onPressed: () => _showBanks(context, status, now),
              child: const Text('Stand je Bank'),
            ),
          ),
        if (!startable) const SizedBox(height: 8),
        if (question != null)
          BankQuestionPanel(
            key: ValueKey(question.qid),
            controller: controller,
            question: question,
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
        else if (!startable && status.waitMinutes > 0)
          Text(
            status.waitMinutes == 1
                ? 'Erneut abrufen geht in einer Minute. Banken erlauben '
                      'nur wenige Abrufe am Tag.'
                : 'Erneut abrufen geht in ${status.waitMinutes} Minuten. '
                      'Banken erlauben nur wenige Abrufe am Tag.',
            style: textTheme.bodyMedium,
          )
        else if (!startable)
          Text(
            status.keyMissing
                ? 'Sobald der Schlüssel da ist, geht der Abruf wieder von '
                      'hier.'
                : 'Diese Banken lassen sich nur in der Weboberfläche abrufen.',
            style: textTheme.bodyMedium,
          ),
      ],
    );
  }
}

/// Abschnitt der Karte mit dem Zeitpunkt des letzten Abrufs.
class _Head extends StatelessWidget {
  const _Head({required this.label, required this.text});

  final String label;
  final String text;

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: textTheme.labelMedium),
        const SizedBox(height: 4),
        Text(text, style: textTheme.titleMedium),
      ],
    );
  }
}

/// Zwei gleich breite Spalten; fehlt links etwas, bleibt die Stelle leer.
class _TwoColumns extends StatelessWidget {
  const _TwoColumns({required this.left, required this.right});

  final Widget? left;
  final Widget right;

  @override
  Widget build(BuildContext context) => Row(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      Expanded(
        child: Align(alignment: Alignment.topLeft, child: left),
      ),
      const SizedBox(width: 8),
      Expanded(
        child: Align(alignment: Alignment.topLeft, child: right),
      ),
    ],
  );
}

/// Holt die Kurse der Depots, gleich beim Bankabruf. Anders als bei den Banken
/// gibt es dafür keine Wartezeit.
class _PricesButton extends StatefulWidget {
  const _PricesButton({required this.controller});

  final MobileConnectionController controller;

  @override
  State<_PricesButton> createState() => _PricesButtonState();
}

class _PricesButtonState extends State<_PricesButton> {
  bool _fetching = false;

  Future<void> _fetch() async {
    setState(() => _fetching = true);
    final messenger = ScaffoldMessenger.maybeOf(context);
    final result = await widget.controller.request(
      'POST',
      '/api/v1/holdings/prices',
      reload: true,
    );
    if (mounted) setState(() => _fetching = false);
    final updated = result.data?['updated'];
    final failed = result.data?['failed'];
    final fetched = updated == 1 ? '1 Kurs geholt' : '$updated Kurse geholt';
    messenger
      ?..hideCurrentSnackBar()
      ..showSnackBar(
        SnackBar(
          content: Text(
            result.error ??
                (failed is int && failed > 0
                    ? '$fetched, $failed nicht.'
                    : '$fetched.'),
          ),
        ),
      );
  }

  @override
  Widget build(BuildContext context) => OutlinedButton.icon(
    onPressed: _fetching ? null : _fetch,
    // Gleich breit wie das Symbol, damit die Zeile beim Holen nicht umbricht.
    icon: _fetching
        ? const SizedBox(
            width: 18,
            height: 18,
            child: CircularProgressIndicator(strokeWidth: 2),
          )
        : const Icon(Icons.trending_up_rounded, size: 18),
    label: const Text('Kurse abrufen'),
  );
}
