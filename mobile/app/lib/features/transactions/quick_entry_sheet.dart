import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/design/category_looks.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/networking/mobile_models.dart';
import 'receipts_section.dart';

/// Was nach dem Schließen des Schnell-Eintrags passieren soll.
enum QuickEntryResult { saved, fullEditor, scan }

/// Höchstens so viele Kategorien stehen als Knopf da; der Rest im Editor.
const quickEntryCategoryCount = 8;

/// Die Kategorien für den Schnell-Eintrag: zuerst die, die in den geladenen
/// Umsätzen von Hand zuletzt benutzt wurden, dann Ausgabe-Kategorien ohne
/// Oberkategorie in der Reihenfolge des Servers. Gespeichert wird nichts.
List<ServerCategory> quickEntryCategories(
  List<ServerCategory> categories,
  List<Map<String, dynamic>> recentItems,
) {
  final byId = {for (final c in categories) c.id: c};
  final picked = <ServerCategory>[];
  void add(ServerCategory? category) {
    if (category == null || category.kind != 'expense') return;
    if (picked.any((c) => c.id == category.id)) return;
    if (picked.length < quickEntryCategoryCount) picked.add(category);
  }

  for (final item in recentItems) {
    if (item['manual'] != true) continue;
    final category = item['category'];
    if (category is Map && category['id'] is int) {
      add(byId[category['id'] as int]);
    }
  }
  for (final category in categories) {
    if (category.parentId == null) add(category);
  }
  return picked;
}

/// Bargeld und andere Ausgaben ohne Bankabruf in zwei Tipps: Betrag, Kategorie,
/// fertig. Datum ist heute; Empfänger, Notiz und alles Weitere gibt es über
/// „Alle Angaben“ im vollständigen Editor.
Future<QuickEntryResult?> showQuickEntrySheet(
  BuildContext context,
  MobileConnectionController controller, {
  int? amountCents,
  String? where,
  String? date,
  PickedReceipt? receipt,
}) {
  return showModalBottomSheet<QuickEntryResult>(
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
    builder: (_) => QuickEntrySheet(
      controller: controller,
      amountCents: amountCents,
      where: where,
      date: date,
      receipt: receipt,
    ),
  );
}

class QuickEntrySheet extends StatefulWidget {
  const QuickEntrySheet({
    required this.controller,
    this.amountCents,
    this.where,
    this.date,
    this.receipt,
    super.key,
  });

  final MobileConnectionController controller;

  /// Vorgaben aus einem gelesenen Kassenbon.
  final int? amountCents;
  final String? where;

  /// Tag im Format JJJJ-MM-TT; ohne Angabe heute.
  final String? date;

  /// Das Foto des Bons; es wird nach dem Speichern als Beleg angehängt.
  final PickedReceipt? receipt;

  @override
  State<QuickEntrySheet> createState() => _QuickEntrySheetState();
}

class _QuickEntrySheetState extends State<QuickEntrySheet> {
  final _amount = TextEditingController();
  final _where = TextEditingController();

  /// Bleibt für jeden Speicherversuch gleich, damit der Server eine
  /// wiederholte Anfrage nach einer abgebrochenen Verbindung erkennt.
  final String _requestId = newClientRequestId();

  int? _accountId;
  ServerCategory? _category;
  bool _saving = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    final cents = widget.amountCents;
    if (cents != null && cents > 0) {
      _amount.text =
          '${cents ~/ 100},${(cents % 100).toString().padLeft(2, '0')}';
    }
    _where.text = widget.where ?? '';
    final accounts = widget.controller.manualAccounts;
    // Bargeld zuerst, weil es der häufigste Fall ist.
    final cash = accounts.where((a) => a.type == 'cash');
    _accountId = cash.isNotEmpty
        ? cash.first.id
        : accounts.isNotEmpty
        ? accounts.first.id
        : null;
  }

  @override
  void dispose() {
    _amount.dispose();
    _where.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    if (_saving) return;
    final cents = parseAmountToCents(_amount.text);
    final accountId = _accountId;
    final category = _category;
    if (cents == null) {
      setState(() => _error = 'Bitte einen Betrag größer als 0 eingeben.');
      return;
    }
    if (category == null) {
      setState(() => _error = 'Bitte wähle, wofür das Geld war.');
      return;
    }
    if (accountId == null) {
      setState(() => _error = 'Bitte wähle ein Konto.');
      return;
    }
    final where = _where.text.trim();
    setState(() {
      _saving = true;
      _error = null;
    });
    final day = DateTime.tryParse(widget.date ?? '') ?? DateTime.now();
    final created = await widget.controller.createTransactionWithId({
      'client_request_id': _requestId,
      'account_id': accountId,
      'booking_date': formatIsoDate(day),
      'amount_cents': -cents,
      'counterparty': where.isEmpty ? category.name : where,
      'category_id': category.id,
    });
    final failure = created.error;
    final receipt = widget.receipt;
    if (failure == null && receipt != null && created.id != null) {
      final attached = await widget.controller.addReceipt(
        created.id!,
        receipt.name,
        receipt.bytes,
      );
      if (attached != null) {
        if (!mounted) return;
        // Der Umsatz ist gespeichert; nur der Beleg fehlt.
        Navigator.of(context).pop(QuickEntryResult.saved);
        ScaffoldMessenger.maybeOf(context)?.showSnackBar(
          SnackBar(content: Text('Beleg nicht angehängt: $attached')),
        );
        return;
      }
    }
    if (!mounted) return;
    if (failure == null) {
      Navigator.of(context).pop(QuickEntryResult.saved);
      return;
    }
    setState(() {
      _saving = false;
      _error = failure;
    });
  }

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    final controller = widget.controller;
    final accounts = controller.manualAccounts;
    final categories = quickEntryCategories(
      controller.categories,
      controller.transactionItems,
    );
    final amountStyle = TextStyle(
      fontFamily: AppTheme.displayFamily,
      fontFamilyFallback: AppTheme.displayFallback,
      color: klar.ink,
      fontSize: 40,
      height: 1.15,
      fontWeight: FontWeight.w700,
      letterSpacing: -1.4,
    );
    UnderlineInputBorder line(Color color) =>
        UnderlineInputBorder(borderSide: BorderSide(color: color, width: 2));

    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              children: [
                Expanded(
                  child: Text('Ausgabe eintragen', style: textTheme.titleLarge),
                ),
                if (widget.receipt == null && controller.canScanReceipts)
                  IconButton(
                    tooltip: 'Kassenbon fotografieren',
                    onPressed: _saving
                        ? null
                        : () =>
                              Navigator.of(context).pop(QuickEntryResult.scan),
                    icon: const Icon(Icons.document_scanner_outlined),
                  ),
              ],
            ),
            if (widget.receipt != null)
              Text(
                'Mit Foto vom Bon; es wird als Beleg angehängt.',
                style: textTheme.bodySmall,
              ),
            const SizedBox(height: 12),
            Center(child: Text('Betrag in Euro', style: textTheme.bodyMedium)),
            TextField(
              controller: _amount,
              autofocus: true,
              enabled: !_saving,
              textAlign: TextAlign.center,
              style: amountStyle,
              keyboardType: const TextInputType.numberWithOptions(
                decimal: true,
              ),
              decoration: InputDecoration(
                hintText: '0,00',
                hintStyle: amountStyle.copyWith(color: klar.fieldBorder),
                filled: false,
                contentPadding: const EdgeInsets.symmetric(vertical: 6),
                border: line(klar.brand),
                enabledBorder: line(klar.brand),
                focusedBorder: line(klar.brand),
                disabledBorder: line(klar.border),
              ),
            ),
            const SizedBox(height: 18),
            Text('Wofür?', style: textTheme.titleSmall),
            const SizedBox(height: 8),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                for (final category in categories)
                  ChoiceChip(
                    avatar: _category?.id == category.id
                        ? null
                        : switch (controller.lookOfCategory(id: category.id)) {
                            final look => Icon(
                              look.icon ?? Icons.label_outline_rounded,
                              color: look.tint.of(context).strong,
                            ),
                          },
                    label: Text(category.name),
                    selected: _category?.id == category.id,
                    onSelected: _saving
                        ? null
                        : (_) => setState(() {
                            _category = category;
                            _error = null;
                          }),
                  ),
              ],
            ),
            if (accounts.length > 1) ...[
              const SizedBox(height: 18),
              Text('Von welchem Konto?', style: textTheme.titleSmall),
              const SizedBox(height: 8),
              Wrap(
                spacing: 8,
                runSpacing: 8,
                children: [
                  for (final account in accounts)
                    ChoiceChip(
                      label: Text(account.name),
                      selected: _accountId == account.id,
                      onSelected: _saving
                          ? null
                          : (_) => setState(() => _accountId = account.id),
                    ),
                ],
              ),
            ],
            const SizedBox(height: 14),
            TextField(
              controller: _where,
              enabled: !_saving,
              maxLength: 100,
              textCapitalization: TextCapitalization.sentences,
              decoration: const InputDecoration(
                labelText: 'Wo? (optional)',
                counterText: '',
              ),
            ),
            if (_error != null) ...[
              const SizedBox(height: 10),
              Text(_error!, style: TextStyle(color: klar.warn, fontSize: 13)),
            ],
            const SizedBox(height: 16),
            FilledButton(
              style: FilledButton.styleFrom(
                minimumSize: const Size.fromHeight(52),
              ),
              onPressed: _saving ? null : _save,
              child: Text(_saving ? 'Wird gespeichert …' : 'Eintragen'),
            ),
            const SizedBox(height: 4),
            TextButton(
              onPressed: _saving
                  ? null
                  : () =>
                        Navigator.of(context).pop(QuickEntryResult.fullEditor),
              child: const Text('Alle Angaben (Einnahme, Datum, Notiz)'),
            ),
          ],
        ),
      ),
    );
  }
}
