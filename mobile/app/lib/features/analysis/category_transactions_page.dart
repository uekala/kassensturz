import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/formatting.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/networking/mobile_models.dart';
import '../../core/widgets/klar_widgets.dart';
import '../transactions/transaction_editor_page.dart';

int _int(dynamic value) => value is int ? value : 0;

/// Die Buchungen hinter einer Kategorie der Auswertung, für einen Monat.
/// Unterkategorien und aufgeteilte Teile anderer Buchungen gehören dazu.
class CategoryTransactionsPage extends StatefulWidget {
  const CategoryTransactionsPage({
    required this.controller,
    required this.categoryId,
    required this.name,
    required this.month,
    required this.cents,
    this.onEditBudget,
    super.key,
  });

  /// Öffnet das Budget dieser Kategorie; null, wenn es keins gibt oder es nicht
  /// geändert werden darf.
  final VoidCallback? onEditBudget;

  final MobileConnectionController controller;
  final int categoryId;
  final String name;

  /// Der Monat der Auswertung als `YYYY-MM`.
  final String month;

  /// Was die Auswertung für diese Kategorie zeigt.
  final int cents;

  @override
  State<CategoryTransactionsPage> createState() =>
      _CategoryTransactionsPageState();
}

class _CategoryTransactionsPageState extends State<CategoryTransactionsPage> {
  Map<String, dynamic>? _data;
  String? _error;
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    final controller = widget.controller;
    final part = controller.canFilterParts ? controller.viewPart : null;
    final result = await controller.readOnce(
      (api) => api.transactions(
        limit: 100,
        month: widget.month,
        categoryId: widget.categoryId,
        part: part,
      ),
    );
    if (!mounted) return;
    setState(() {
      _loading = false;
      _error = result.error;
      if (result.data != null) _data = result.data;
    });
  }

  Future<void> _open(Map<String, dynamic> item) async {
    final ServerTransaction existing;
    try {
      existing = ServerTransaction.fromJson(item);
    } on FormatException {
      return;
    }
    final saved = await Navigator.of(context).push<bool>(
      MaterialPageRoute(
        builder: (_) => TransactionEditorPage(
          controller: widget.controller,
          existing: existing,
        ),
      ),
    );
    if (saved == true) _load();
  }

  static String _detail(Map<String, dynamic> item) {
    final category = item['category'];
    return <String>[
      if (item['counterparty'] is String) item['counterparty'] as String,
      if (category is Map && category['name'] is String)
        category['name'] as String,
    ].join(' · ');
  }

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    final items = <Map<String, dynamic>>[
      for (final item in (_data?['items'] as List?) ?? const [])
        if (item is Map) Map<String, dynamic>.from(item),
    ];
    final total = _int(_data?['total']);
    return Scaffold(
      appBar: AppBar(
        title: Text(widget.name, maxLines: 1, overflow: TextOverflow.ellipsis),
        actions: [
          if (widget.onEditBudget != null)
            IconButton(
              tooltip: 'Budget ändern',
              onPressed: widget.onEditBudget,
              icon: const Icon(Icons.edit_outlined),
            ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: _load,
        child: ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: const EdgeInsets.fromLTRB(20, 4, 20, 32),
          children: [
            if (_loading)
              const LinearProgressIndicator(minHeight: 2)
            else
              const SizedBox(height: 2),
            const SizedBox(height: 14),
            AmountHeadline(
              label: 'Ausgegeben im ${monthLabel(widget.month)}',
              amount: formatEuro(widget.cents / 100),
              size: 36,
            ),
            if (_error != null) ...[
              const SizedBox(height: 10),
              Text(
                _error!,
                style: textTheme.bodySmall?.copyWith(color: klar.warn),
              ),
            ],
            const SizedBox(height: 20),
            if (_data != null && items.isEmpty)
              const QuietMessage('Keine Buchungen in diesem Monat.')
            else
              for (final item in items)
                EntryRow(
                  title: formatShortDate(
                    item['booking_date']?.toString() ?? '',
                  ),
                  detail: _detail(item),
                  amount: formatSignedEuro(_int(item['amount_cents']) / 100),
                  positive: _int(item['amount_cents']) > 0,
                  onTap: () => _open(item),
                ),
            if (total > items.length) ...[
              const SizedBox(height: 10),
              Text(
                'Die ersten ${items.length} von $total Buchungen.',
                style: textTheme.bodySmall,
              ),
            ],
            if (items.isNotEmpty) ...[
              const SizedBox(height: 10),
              Text(
                'Aufgeteilte Buchungen stehen mit ihrem ganzen Betrag da; '
                'in der Summe zählt nur der Teil dieser Kategorie.',
                style: textTheme.bodySmall,
              ),
            ],
          ],
        ),
      ),
    );
  }
}

const _monthNames = [
  'Januar',
  'Februar',
  'März',
  'April',
  'Mai',
  'Juni',
  'Juli',
  'August',
  'September',
  'Oktober',
  'November',
  'Dezember',
];

/// „2026-03“ als „März 2026“.
String monthLabel(String month) {
  final parts = month.split('-');
  final year = parts.isNotEmpty ? parts[0] : '';
  final index = parts.length > 1 ? (int.tryParse(parts[1]) ?? 0) - 1 : -1;
  if (index < 0 || index > 11) return month;
  return '${_monthNames[index]} $year';
}
