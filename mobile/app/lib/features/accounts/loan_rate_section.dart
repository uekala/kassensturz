import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/networking/mobile_connection_controller.dart';

/// Vergleichbare Form eines Empfängernamens: ohne doppelte Leerzeichen, klein.
String payeeKey(String? name) =>
    (name ?? '').trim().split(RegExp(r'\s+')).join(' ').toLowerCase();

/// Bei einer Abbuchung: ob sie die Rate eines Kredits ist. Die Wahl verknüpft den
/// Kredit mit dem Empfänger, dann zählt jede Abbuchung an ihn als Rate. Zeigt
/// nichts, solange es keinen Kredit gibt.
class LoanRateSection extends StatefulWidget {
  const LoanRateSection({
    required this.controller,
    required this.transactionId,
    required this.counterparty,
    super.key,
  });

  final MobileConnectionController controller;
  final int transactionId;
  final String counterparty;

  @override
  State<LoanRateSection> createState() => _LoanRateSectionState();
}

class _LoanRateSectionState extends State<LoanRateSection> {
  List<({int id, String name, String? payee})> _loans = const [];
  bool _loaded = false;
  bool _saving = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final result = await widget.controller.readOnce((api) => api.loans());
    if (!mounted) return;
    final raw = result.data?['items'];
    setState(() {
      _loaded = true;
      _loans = [
        if (raw is List)
          for (final item in raw.whereType<Map>())
            if (item['id'] is int)
              (
                id: item['id'] as int,
                name: item['name']?.toString() ?? 'Kredit',
                payee: item['payee'] is String ? item['payee'] as String : null,
              ),
      ];
    });
  }

  /// Der Kredit, dessen Rate an diesen Empfänger geht; null, wenn keiner.
  ({int id, String name, String? payee})? get _current {
    final key = payeeKey(widget.counterparty);
    for (final loan in _loans) {
      if (loan.payee != null && payeeKey(loan.payee) == key) return loan;
    }
    return null;
  }

  Future<void> _pick() async {
    final current = _current;
    final picked = await showDialog<int>(
      context: context,
      builder: (dialogContext) => SimpleDialog(
        title: const Text('Rate für welchen Kredit?'),
        children: [
          SimpleDialogOption(
            onPressed: () => Navigator.of(dialogContext).pop(0),
            child: const Text('Keinen'),
          ),
          for (final loan in _loans)
            SimpleDialogOption(
              onPressed: () => Navigator.of(dialogContext).pop(loan.id),
              child: Text(loan.name),
            ),
        ],
      ),
    );
    if (picked == null || !mounted || picked == (current?.id ?? 0)) return;
    final messenger = ScaffoldMessenger.of(context);
    setState(() => _saving = true);
    String? error;
    if (picked == 0) {
      error = await widget.controller.linkLoanPayee(current!.id, null);
    } else {
      error = await widget.controller.linkLoanPayee(
        picked,
        widget.transactionId,
      );
    }
    if (!mounted) return;
    setState(() => _saving = false);
    final name = _loans.where((l) => l.id == picked).firstOrNull?.name;
    messenger.showSnackBar(
      SnackBar(
        content: Text(
          error ??
              (picked == 0
                  ? 'Verknüpfung gelöst.'
                  : 'Abbuchungen an ${widget.counterparty.trim()} zählen '
                        'jetzt als Rate für $name.'),
        ),
      ),
    );
    if (error == null) await _load();
  }

  @override
  Widget build(BuildContext context) {
    if (!_loaded || _loans.isEmpty) return const SizedBox.shrink();
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    final current = _current;
    return Padding(
      padding: const EdgeInsets.only(top: 14),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('Rate für Kredit', style: textTheme.labelMedium),
          const SizedBox(height: 6),
          Material(
            color: klar.surface,
            clipBehavior: Clip.antiAlias,
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(12),
              side: BorderSide(color: klar.fieldBorder, width: 1.5),
            ),
            child: InkWell(
              onTap: _saving ? null : _pick,
              child: Padding(
                padding: const EdgeInsets.symmetric(
                  horizontal: 14,
                  vertical: 14,
                ),
                child: Row(
                  children: [
                    Expanded(
                      child: Text(
                        current?.name ?? 'Keinen',
                        style: textTheme.bodyLarge,
                      ),
                    ),
                    const Icon(Icons.expand_more_rounded),
                  ],
                ),
              ),
            ),
          ),
          const SizedBox(height: 4),
          Text(
            current == null
                ? 'Wählst du einen Kredit, zählt jede Abbuchung an diesen '
                      'Empfänger als Rate und senkt die Restschuld.'
                : 'Jede Abbuchung an diesen Empfänger zählt als Rate.',
            style: textTheme.bodySmall,
          ),
        ],
      ),
    );
  }
}
