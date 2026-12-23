import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/formatting.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/widgets/klar_widgets.dart';
import 'quick_entry_sheet.dart';
import 'receipt_items_page.dart';
import 'receipts_section.dart';

int? _int(dynamic value) => value is int ? value : null;

/// Was der Server auf dem Bon gelesen hat, in einer Zeile.
String receiptScanSummary(Map<String, dynamic> result) {
  final parts = <String>[
    if (_int(result['amount_cents']) case final cents?) formatEuro(cents / 100),
    if (result['date'] is String) formatShortDate(result['date'] as String),
    if (result['merchant'] is String) result['merchant'] as String,
  ];
  return parts.join(' · ');
}

/// Kassenbon fotografieren: Der Server liest Betrag, Datum und Geschäft und
/// sucht passende Buchungen. Ein Tipp hängt das Foto als Beleg an; ohne
/// passende Buchung lässt sich daraus eine Ausgabe eintragen. Das Foto bleibt
/// nur im Speicher, bis es am Server liegt.
class ReceiptScanPage extends StatefulWidget {
  const ReceiptScanPage({
    required this.controller,
    this.picker = pickReceiptPhoto,
    super.key,
  });

  final MobileConnectionController controller;
  final ReceiptPicker picker;

  @override
  State<ReceiptScanPage> createState() => _ReceiptScanPageState();
}

class _ReceiptScanPageState extends State<ReceiptScanPage> {
  PickedReceipt? _photo;
  Map<String, dynamic>? _result;
  String? _error;
  bool _busy = false;
  bool _splitItems = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _take(camera: true));
  }

  Future<void> _take({required bool camera}) async {
    final PickedReceipt? photo;
    try {
      photo = await widget.picker(camera: camera);
    } on Object {
      if (mounted) {
        setState(() => _error = 'Die Kamera ließ sich nicht öffnen.');
      }
      return;
    }
    if (photo == null || !mounted) return;
    setState(() {
      _photo = photo;
      _result = null;
      _error = null;
      _busy = true;
    });
    final answer = await widget.controller.readOnce(
      (api) => api.scanReceipt(photo!.bytes),
    );
    if (!mounted) return;
    setState(() {
      _busy = false;
      _result = answer.data;
      _error = answer.error;
    });
  }

  Future<void> _attach(Map<String, dynamic> item) async {
    final photo = _photo;
    final id = _int(item['id']);
    if (photo == null || id == null) return;
    setState(() => _busy = true);
    final failure = await widget.controller.addReceipt(
      id,
      photo.name,
      photo.bytes,
    );
    if (!mounted) return;
    if (failure != null) {
      setState(() {
        _busy = false;
        _error = failure;
      });
      return;
    }
    final messenger = ScaffoldMessenger.maybeOf(context);
    if (_splitItems) {
      Navigator.of(context).pushReplacement<bool, void>(
        MaterialPageRoute(
          builder: (_) => ReceiptItemsPage(
            controller: widget.controller,
            transactionId: id,
          ),
        ),
      );
    } else {
      Navigator.of(context).pop();
    }
    messenger?.showSnackBar(const SnackBar(content: Text('Beleg angehängt.')));
  }

  Future<void> _book() async {
    final result = _result ?? const <String, dynamic>{};
    final saved = await showQuickEntrySheet(
      context,
      widget.controller,
      amountCents: _int(result['amount_cents']),
      where: result['merchant'] as String?,
      date: result['date'] as String?,
      receipt: _photo,
    );
    if (saved == QuickEntryResult.saved && mounted) {
      Navigator.of(context).pop();
      ScaffoldMessenger.maybeOf(context)?.showSnackBar(
        const SnackBar(content: Text('Auf dem Server gespeichert.')),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    final result = _result;
    final matches = <Map<String, dynamic>>[
      if (result?['matches'] is List)
        for (final item in (result!['matches'] as List).whereType<Map>())
          Map<String, dynamic>.from(item),
    ];
    final summary = result == null ? '' : receiptScanSummary(result);
    final canBook = widget.controller.manualAccounts.isNotEmpty;

    return Scaffold(
      appBar: AppBar(title: const Text('Kassenbon')),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
        children: [
          if (_busy) const LinearProgressIndicator(minHeight: 2),
          if (_photo == null && !_busy)
            const QuietMessage(
              'Fotografiere den Bon von oben, gerade und gut beleuchtet. '
              'Kassensturz liest Betrag, Datum und Geschäft.',
            ),
          if (_busy && result == null)
            const QuietMessage('Der Bon wird gelesen …'),
          if (_error != null) ...[
            const SizedBox(height: 10),
            Text(_error!, style: TextStyle(color: klar.warn, fontSize: 13)),
          ],
          if (result != null) ...[
            const SizedBox(height: 8),
            Text('Gelesen', style: textTheme.bodyMedium),
            const SizedBox(height: 4),
            Text(
              summary.isEmpty ? 'Nichts Lesbares gefunden.' : summary,
              style: textTheme.titleLarge,
            ),
            const SizedBox(height: 22),
            if (matches.isNotEmpty) ...[
              const SectionTitle('Passende Buchung'),
              const SizedBox(height: 4),
              Text(
                'Antippen hängt das Foto als Beleg an.',
                style: textTheme.bodySmall,
              ),
              if (widget.controller.canSplitReceipt)
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Danach nach Artikeln aufteilen'),
                  value: _splitItems,
                  onChanged: _busy
                      ? null
                      : (value) => setState(() => _splitItems = value),
                ),
              const SizedBox(height: 6),
              for (final item in matches)
                EntryRow(
                  title: item['counterparty']?.toString() ?? 'Buchung',
                  detail: <String>[
                    formatShortDate(item['booking_date']?.toString() ?? ''),
                    if (item['account_name'] is String)
                      item['account_name'] as String,
                    if ((_int(item['receipt_count']) ?? 0) > 0) 'hat Beleg',
                  ].join(' · '),
                  amount: formatSignedEuro(
                    (_int(item['amount_cents']) ?? 0) / 100,
                  ),
                  onTap: _busy ? null : () => _attach(item),
                ),
            ] else
              Text(
                'Keine Buchung über diesen Betrag in den Tagen um den Bon. '
                'Kommt die Abbuchung noch, hängst du das Foto später im '
                'Umsatz an.',
                style: textTheme.bodyMedium,
              ),
            const SizedBox(height: 18),
            if (canBook)
              OutlinedButton.icon(
                onPressed: _busy ? null : _book,
                icon: const Icon(Icons.payments_outlined),
                label: const Text('Als Bar-Ausgabe eintragen'),
              ),
          ],
          const SizedBox(height: 10),
          Wrap(
            spacing: 8,
            children: [
              TextButton.icon(
                onPressed: _busy ? null : () => _take(camera: true),
                icon: const Icon(Icons.photo_camera_outlined),
                label: Text(_photo == null ? 'Foto aufnehmen' : 'Neues Foto'),
              ),
              TextButton.icon(
                onPressed: _busy ? null : () => _take(camera: false),
                icon: const Icon(Icons.photo_library_outlined),
                label: const Text('Aus der Galerie'),
              ),
            ],
          ),
        ],
      ),
    );
  }
}
