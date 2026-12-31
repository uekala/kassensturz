import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/design/category_icons.dart';
import '../../core/formatting.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/networking/mobile_models.dart';
import '../../core/widgets/klar_widgets.dart';
import '../../core/widgets/part_filter.dart';
import '../analysis/category_transactions_page.dart' show monthLabel;
import '../budget/triage_page.dart';
import 'planned_sheet.dart';
import 'planned_transactions.dart';
import 'transaction_editor_page.dart';

class TransactionsPage extends StatefulWidget {
  const TransactionsPage({required this.controller, super.key});

  final MobileConnectionController controller;

  @override
  State<TransactionsPage> createState() => _TransactionsPageState();
}

class _TransactionsPageState extends State<TransactionsPage> {
  final _search = TextEditingController();
  Timer? _searchDelay;

  /// Ausgewählte Buchungen zum gemeinsamen Zuordnen; leer heißt: keine Auswahl.
  final Set<int> _selected = {};
  bool _bulkBusy = false;

  final _scroll = ScrollController();

  /// Das Geplante über den Buchungen; seine Höhe sagt, wo „Heute“ beginnt.
  final _plannedKey = GlobalKey();

  /// Wofür die Liste zuletzt an „Heute“ gestellt wurde. Danach bestimmt der Finger.
  String? _placedFor;

  @override
  void dispose() {
    _scroll.dispose();
    _searchDelay?.cancel();
    _search.dispose();
    super.dispose();
  }

  /// Wartet auf eine Tipp-Pause, damit nicht jeder Buchstabe den Server fragt.
  void _onSearchChanged(String value) {
    setState(() {});
    _searchDelay?.cancel();
    _searchDelay = Timer(
      const Duration(milliseconds: 400),
      () => widget.controller.setTransactionSearch(value),
    );
  }

  /// Öffnet die Liste bei „Heute“, das Nächste steht direkt darüber. Weiter oben
  /// liegt, was später im Monat kommt.
  void _placeAtToday(String view) {
    if (_placedFor == view) return;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted || !_scroll.hasClients || _placedFor == view) return;
      final box = _plannedKey.currentContext?.findRenderObject();
      if (box is! RenderBox || !box.hasSize) {
        // Weit unten ist das Geplante nicht aufgebaut; oben steht es im nächsten Bild.
        if (_scroll.offset > 0) {
          _scroll.jumpTo(0);
          setState(() {});
        }
        return;
      }
      final position = _scroll.position;
      _placedFor = view;
      _scroll.jumpTo(
        (box.size.height - position.viewportDimension * 0.45).clamp(
          0.0,
          position.maxScrollExtent,
        ),
      );
    });
  }

  void _applySearch(String value) {
    _searchDelay?.cancel();
    widget.controller.setTransactionSearch(value);
  }

  void _clearSearch() {
    _search.clear();
    setState(() {});
    _applySearch('');
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: widget.controller,
      builder: (context, _) => _buildLive(context, widget.controller),
    );
  }

  Future<void> _openEditor(
    MobileConnectionController controller, {
    Map<String, dynamic>? item,
  }) async {
    ServerTransaction? existing;
    if (item != null) {
      try {
        existing = ServerTransaction.fromJson(item);
      } on FormatException {
        // Ein älterer Server sendet die zum Bearbeiten nötigen Felder nicht.
        _showMessage(
          'Bitte aktualisiere den Kassensturz-Server, um Umsätze '
          'zu bearbeiten.',
        );
        return;
      }
    }
    final saved = await Navigator.of(context).push<bool>(
      MaterialPageRoute(
        builder: (_) =>
            TransactionEditorPage(controller: controller, existing: existing),
      ),
    );
    if (saved == true) _showMessage('Auf dem Server gespeichert.');
  }

  void _toggle(Map<String, dynamic> item) {
    final id = item['id'];
    if (id is! int) return;
    setState(() {
      if (!_selected.remove(id)) _selected.add(id);
    });
  }

  void _clearSelection() => setState(_selected.clear);

  Future<void> _bulkCategory(MobileConnectionController controller) async {
    const kinds = {'expense': 0, 'income': 1, 'transfer': 2};
    final categories = [...controller.categories]
      ..sort((a, b) => (kinds[a.kind] ?? 3).compareTo(kinds[b.kind] ?? 3));
    final picked = await showDialog<int>(
      context: context,
      builder: (dialogContext) => SimpleDialog(
        title: Text('Kategorie für ${_selected.length} Buchungen'),
        children: [
          for (final category in categories)
            SimpleDialogOption(
              onPressed: () => Navigator.of(dialogContext).pop(category.id),
              child: Text(
                category.parentId == null
                    ? category.name
                    : '   ${category.name}',
              ),
            ),
        ],
      ),
    );
    if (picked == null) return;
    await _runBulk(
      () => controller.bulkUpdateTransactions(
        _selected.toList(),
        categoryId: picked,
      ),
    );
  }

  Future<void> _bulkProject(MobileConnectionController controller) async {
    setState(() => _bulkBusy = true);
    final result = await controller.readOnce((api) => api.projects());
    if (!mounted) return;
    setState(() => _bulkBusy = false);
    if (result.data == null) {
      _showMessage(result.error ?? 'Projekte ließen sich nicht laden.');
      return;
    }
    final items = result.data!['items'];
    final projects = <int, String>{
      if (items is List)
        for (final item in items.whereType<Map>())
          if (item['id'] is int && item['archived'] != true)
            item['id'] as int: item['name']?.toString() ?? 'Projekt',
    };
    final picked = await showDialog<int>(
      context: context,
      builder: (dialogContext) => SimpleDialog(
        title: Text('Projekt für ${_selected.length} Buchungen'),
        children: [
          for (final entry in projects.entries)
            SimpleDialogOption(
              onPressed: () => Navigator.of(dialogContext).pop(entry.key),
              child: Text(entry.value),
            ),
          if (projects.isEmpty)
            const Padding(
              padding: EdgeInsets.symmetric(horizontal: 24, vertical: 8),
              child: Text('Noch kein Projekt angelegt.'),
            ),
          SimpleDialogOption(
            onPressed: () => Navigator.of(dialogContext).pop(0),
            child: const Text('Aus dem Projekt nehmen'),
          ),
        ],
      ),
    );
    if (picked == null) return;
    await _runBulk(
      () => controller.bulkUpdateTransactions(
        _selected.toList(),
        project: (id: picked == 0 ? null : picked),
      ),
    );
  }

  Future<void> _runBulk(Future<String?> Function() call) async {
    final count = _selected.length;
    setState(() => _bulkBusy = true);
    final error = await call();
    if (!mounted) return;
    setState(() {
      _bulkBusy = false;
      if (error == null) _selected.clear();
    });
    _showMessage(
      error ??
          (count == 1
              ? 'Eine Buchung geändert.'
              : '$count Buchungen geändert.'),
    );
  }

  Widget _selectionBar(MobileConnectionController controller) {
    final textTheme = Theme.of(context).textTheme;
    return Row(
      children: [
        IconButton(
          tooltip: 'Auswahl aufheben',
          onPressed: _bulkBusy ? null : _clearSelection,
          icon: const Icon(Icons.close_rounded),
        ),
        Expanded(
          child: Text(
            '${_selected.length} ausgewählt',
            style: textTheme.titleMedium,
          ),
        ),
        SoftButton(
          label: 'Kategorie',
          onPressed: _bulkBusy ? null : () => _bulkCategory(controller),
        ),
        if (controller.canShowProjects) ...[
          const SizedBox(width: 8),
          SoftButton(
            label: 'Projekt',
            onPressed: _bulkBusy ? null : () => _bulkProject(controller),
          ),
        ],
      ],
    );
  }

  void _showMessage(String message) {
    if (!mounted) return;
    ScaffoldMessenger.of(
      context,
    ).showSnackBar(SnackBar(content: Text(message)));
  }

  Future<void> _chooseAccountFilter(
    MobileConnectionController controller,
  ) async {
    final picked = await _pickFilter(
      title: 'Konto',
      options: {
        for (final account in controller.accounts) account.id: account.name,
      },
    );
    if (picked == null) return;
    await controller.setTransactionFilter(
      accountId: picked == 0 ? null : picked,
      categoryId: controller.filterCategoryId,
    );
  }

  Future<void> _chooseCategoryFilter(
    MobileConnectionController controller,
  ) async {
    final picked = await _pickFilter(
      title: 'Kategorie',
      options: {
        for (final category in controller.categories)
          category.id: category.name,
      },
    );
    if (picked == null) return;
    await controller.setTransactionFilter(
      accountId: controller.filterAccountId,
      categoryId: picked == 0 ? null : picked,
    );
  }

  /// Gibt die gewählte ID zurück, 0 für „alle“ oder null, wenn der Dialog geschlossen wurde.
  Future<int?> _pickFilter({
    required String title,
    required Map<int, String> options,
  }) {
    return showDialog<int>(
      context: context,
      builder: (dialogContext) => SimpleDialog(
        title: Text(title),
        children: [
          SimpleDialogOption(
            onPressed: () => Navigator.of(dialogContext).pop(0),
            child: const Text('Alle'),
          ),
          for (final entry in options.entries)
            SimpleDialogOption(
              onPressed: () => Navigator.of(dialogContext).pop(entry.key),
              child: Text(entry.value),
            ),
        ],
      ),
    );
  }

  Future<void> _resetFilters(MobileConnectionController controller) async {
    await controller.setTransactionKind(null);
    await controller.setTransactionMonth(null);
    await controller.setTransactionFilter();
    if (controller.canFilterParts) await controller.setViewPart(null);
  }

  Future<void> _chooseMonthFilter(MobileConnectionController controller) async {
    final picked = await showDialog<String>(
      context: context,
      builder: (dialogContext) => SimpleDialog(
        title: const Text('Monat'),
        children: [
          SimpleDialogOption(
            onPressed: () => Navigator.of(dialogContext).pop(''),
            child: const Text('Alle Monate'),
          ),
          for (final month in recentMonths(DateTime.now()))
            SimpleDialogOption(
              onPressed: () => Navigator.of(dialogContext).pop(month),
              child: Text(monthLabel(month)),
            ),
        ],
      ),
    );
    if (picked == null) return;
    await controller.setTransactionMonth(picked.isEmpty ? null : picked);
  }

  /// Alle Filter in einem Fenster, damit die Liste oben beginnt.
  Future<void> _openFilters(MobileConnectionController controller) {
    return showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      isScrollControlled: true,
      builder: (_) => AnimatedBuilder(
        animation: controller,
        builder: (sheetContext, _) {
          final textTheme = Theme.of(sheetContext).textTheme;
          final accountNames = {
            for (final account in controller.accounts) account.id: account.name,
          };
          final categoryNames = {
            for (final category in controller.categories)
              category.id: category.name,
          };
          return SafeArea(
            child: Padding(
              padding: const EdgeInsets.fromLTRB(20, 0, 20, 16),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('Filter', style: textTheme.titleLarge),
                  if (controller.canFilterParts) ...[
                    const SizedBox(height: 14),
                    PartFilter(controller: controller),
                  ],
                  if (controller.canSearchTransactions) ...[
                    const SizedBox(height: 12),
                    SizedBox(
                      width: double.infinity,
                      child: SegmentedButton<String>(
                        showSelectedIcon: false,
                        segments: const [
                          ButtonSegment(value: '', label: Text('Alle')),
                          ButtonSegment(value: 'in', label: Text('Einnahmen')),
                          ButtonSegment(value: 'out', label: Text('Ausgaben')),
                        ],
                        selected: {controller.filterKind ?? ''},
                        onSelectionChanged: (selection) =>
                            controller.setTransactionKind(
                              selection.first.isEmpty ? null : selection.first,
                            ),
                      ),
                    ),
                  ],
                  const SizedBox(height: 12),
                  _FilterButton(
                    label: controller.filterMonth == null
                        ? 'Alle Monate'
                        : monthLabel(controller.filterMonth!),
                    active: controller.filterMonth != null,
                    onPressed: () => _chooseMonthFilter(controller),
                  ),
                  if (controller.canWriteTransactions) ...[
                    const SizedBox(height: 8),
                    _FilterButton(
                      label: _nameOf(
                        accountNames,
                        controller.filterAccountId,
                        'Alle Konten',
                      ),
                      active: controller.filterAccountId != null,
                      onPressed: () => _chooseAccountFilter(controller),
                    ),
                    const SizedBox(height: 8),
                    _FilterButton(
                      label: _nameOf(
                        categoryNames,
                        controller.filterCategoryId,
                        'Alle Kategorien',
                      ),
                      active: controller.filterCategoryId != null,
                      onPressed: () => _chooseCategoryFilter(controller),
                    ),
                  ],
                  const SizedBox(height: 16),
                  Row(
                    children: [
                      TextButton(
                        onPressed: () => _resetFilters(controller),
                        child: const Text('Zurücksetzen'),
                      ),
                      const Spacer(),
                      FilledButton(
                        onPressed: () => Navigator.of(sheetContext).pop(),
                        child: const Text('Fertig'),
                      ),
                    ],
                  ),
                ],
              ),
            ),
          );
        },
      ),
    );
  }

  static String _nameOf(Map<int, String> names, int? id, String fallback) {
    if (id == null) return fallback;
    return names[id] ?? fallback;
  }

  /// Aufeinanderfolgende Buchungen eines Tages gehören in eine Karte.
  static List<List<Map<String, dynamic>>> _days(
    List<Map<String, dynamic>> items,
  ) {
    final days = <List<Map<String, dynamic>>>[];
    for (final item in items) {
      if (days.isEmpty ||
          days.last.first['booking_date'] != item['booking_date']) {
        days.add([]);
      }
      days.last.add(item);
    }
    return days;
  }

  static String _dayLabel(dynamic value) {
    final date = value is String ? DateTime.tryParse(value) : null;
    if (date == null) return 'Ohne Datum';
    final now = DateTime.now();
    final today = DateTime.utc(now.year, now.month, now.day);
    final day = DateTime.utc(date.year, date.month, date.day);
    final distance = today.difference(day).inDays;
    if (distance == 0) return 'Heute';
    if (distance == 1) return 'Gestern';
    if (distance == -1) return 'Morgen';
    return formatDate(date);
  }

  Widget _buildLive(
    BuildContext context,
    MobileConnectionController controller,
  ) {
    final klar = KlarColors.of(context);
    final items = controller.transactionItems;
    final total = controller.transactionTotal;
    final textTheme = Theme.of(context).textTheme;
    final canWrite = controller.canWriteTransactions;
    final canBulk = controller.canBulkEdit;
    final selecting = canBulk && _selected.isNotEmpty;
    final accountNames = {
      for (final account in controller.accounts) account.id: account.name,
    };
    final categoryNames = {
      for (final category in controller.categories) category.id: category.name,
    };
    final countLabel = '$total ${total == 1 ? 'Buchung' : 'Buchungen'}';
    final hasFilterSheet =
        canWrite ||
        controller.canSearchTransactions ||
        controller.canFilterParts;
    final now = DateTime.now();
    final planned = plannedTransactions(controller, now);
    final booked = items.where((item) => isAhead(item, now)).toList();
    final ahead = mergeAhead(booked, planned);
    Widget bookedTile(Map<String, dynamic> item) => _LiveTransactionTile(
      item: item,
      icon: controller.iconOf(item['category']),
      selected: _selected.contains(item['id']),
      onTap: selecting
          ? () => _toggle(item)
          : canWrite
          ? () => _openEditor(controller, item: item)
          : null,
      onLongPress: canBulk && !_bulkBusy ? () => _toggle(item) : null,
    );
    if (planned.isNotEmpty && !controller.financeLoading) {
      // Kommt eine künftige Buchung dazu, wird der Block höher und neu gemessen.
      _placeAtToday(
        '${controller.filterAccountId}/${controller.filterKind}/'
        '${booked.length}',
      );
    } else if (planned.isEmpty && _placedFor != null) {
      // Ohne das Geplante zeigt die Liste Treffer; die beginnen oben.
      _placedFor = null;
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted && _scroll.hasClients) _scroll.jumpTo(0);
      });
    }
    // Was gerade eingeschränkt ist, in Worten; die Suche steht schon im Feld.
    final filters = <String>[
      if (controller.canFilterParts && controller.viewPart == 'own') 'Ich',
      if (controller.canFilterParts && controller.viewPart == 'shared')
        'Gemeinsam',
      if (controller.filterKind == 'in') 'Einnahmen',
      if (controller.filterKind == 'out') 'Ausgaben',
      if (controller.filterAccountId != null)
        _nameOf(accountNames, controller.filterAccountId, 'Konto'),
      if (controller.filterCategoryId != null)
        _nameOf(categoryNames, controller.filterCategoryId, 'Kategorie'),
    ];

    return PopScope(
      // Zurück hebt zuerst die Auswahl auf.
      canPop: !selecting,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) _clearSelection();
      },
      child: Column(
        children: [
          // Suche und Filter bleiben stehen: Die Liste öffnet bei „Heute“, nicht oben.
          Padding(
            padding: const EdgeInsets.fromLTRB(20, 8, 20, 6),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                if (selecting) ...[
                  _selectionBar(controller),
                  if (_bulkBusy) const LinearProgressIndicator(minHeight: 2),
                ] else
                  Row(
                    children: [
                      Expanded(
                        child: controller.canSearchTransactions
                            ? TextField(
                                controller: _search,
                                textInputAction: TextInputAction.search,
                                onChanged: _onSearchChanged,
                                onSubmitted: _applySearch,
                                decoration: InputDecoration(
                                  hintText: 'Suchen',
                                  prefixIcon: const Icon(Icons.search_rounded),
                                  suffixIcon: _search.text.isEmpty
                                      ? null
                                      : IconButton(
                                          tooltip: 'Suche leeren',
                                          onPressed: _clearSearch,
                                          icon: const Icon(Icons.close_rounded),
                                        ),
                                ),
                              )
                            : Text(countLabel, style: textTheme.bodyMedium),
                      ),
                      if (hasFilterSheet) ...[
                        const SizedBox(width: 8),
                        Badge(
                          isLabelVisible: filters.isNotEmpty,
                          label: Text('${filters.length}'),
                          backgroundColor: klar.brand,
                          textColor: klar.onBrand,
                          child: IconButton.outlined(
                            tooltip: 'Filter',
                            onPressed: () => _openFilters(controller),
                            style: IconButton.styleFrom(
                              foregroundColor: klar.ink,
                              minimumSize: const Size(48, 48),
                              side: BorderSide(
                                color: filters.isEmpty
                                    ? klar.fieldBorder
                                    : klar.brand,
                                width: 1.5,
                              ),
                            ),
                            icon: const Icon(
                              Icons.filter_list_rounded,
                              size: 22,
                            ),
                          ),
                        ),
                      ],
                    ],
                  ),
                if (!selecting) ...[
                  const SizedBox(height: 10),
                  _QuickFilters(controller: controller),
                ],
                if (!selecting &&
                    (controller.canSearchTransactions ||
                        filters.isNotEmpty)) ...[
                  const SizedBox(height: 8),
                  Text(
                    filters.isEmpty
                        ? countLabel
                        : '$countLabel · ${filters.join(' · ')}',
                    style: textTheme.bodySmall,
                  ),
                ],
                if (controller.financeError != null) ...[
                  const SizedBox(height: 10),
                  Text(
                    controller.financeError!,
                    style: textTheme.bodySmall?.copyWith(color: klar.warn),
                  ),
                ],
              ],
            ),
          ),
          Expanded(
            child: RefreshIndicator(
              onRefresh: controller.refreshTransactions,
              child: ListView(
                controller: _scroll,
                physics: const AlwaysScrollableScrollPhysics(),
                padding: const EdgeInsets.fromLTRB(20, 0, 20, 32),
                children: [
                  if (ahead.isNotEmpty)
                    Column(
                      key: _plannedKey,
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        for (final day in _days(ahead)) ...[
                          _DayHeading(
                            '${_dayLabel(day.first['booking_date'])}, '
                            '${day.any((item) => item['planned'] == true) ? 'geplant' : 'vorgemerkt'}',
                          ),
                          ListCard(
                            children: [
                              for (final item in day)
                                if (item['planned'] == true)
                                  _LiveTransactionTile(
                                    item: item,
                                    icon: controller.iconOf(item['category']),
                                    onTap: selecting
                                        ? null
                                        : plannedAction(
                                            context,
                                            controller: controller,
                                            item: item,
                                          ),
                                    planned: true,
                                  )
                                else
                                  bookedTile(item),
                            ],
                          ),
                        ],
                      ],
                    ),
                  if (items.isEmpty && controller.financeLoading)
                    const Padding(
                      padding: EdgeInsets.all(28),
                      child: Center(child: CircularProgressIndicator()),
                    )
                  else if (items.isEmpty)
                    _EmptyState(
                      controller.hasTransactionFilter
                          ? 'Keine Buchungen für diese Auswahl.'
                          : 'Noch keine Buchungen vorhanden.',
                    )
                  else
                    for (final day in _days([
                      for (final item in items)
                        if (!isAhead(item, now)) item,
                    ])) ...[
                      _DayHeading(_dayLabel(day.first['booking_date'])),
                      ListCard(
                        children: [for (final item in day) bookedTile(item)],
                      ),
                    ],
                  if (items.length < total) ...[
                    const SizedBox(height: 14),
                    OutlinedButton(
                      onPressed: controller.financeLoading
                          ? null
                          : controller.loadMoreTransactions,
                      child: controller.financeLoading
                          ? const SizedBox(
                              width: 18,
                              height: 18,
                              child: CircularProgressIndicator(strokeWidth: 2),
                            )
                          : const Text('Weitere Buchungen laden'),
                    ),
                  ],
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _FilterButton extends StatelessWidget {
  const _FilterButton({
    required this.label,
    required this.active,
    required this.onPressed,
  });

  final String label;
  final bool active;
  final VoidCallback onPressed;

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    return OutlinedButton(
      onPressed: onPressed,
      style: OutlinedButton.styleFrom(
        backgroundColor: active ? klar.softBrand : klar.card,
        foregroundColor: klar.ink,
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
        side: BorderSide(color: active ? klar.brand : klar.border),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
      ),
      child: Row(
        children: [
          Expanded(
            child: Text(label, maxLines: 1, overflow: TextOverflow.ellipsis),
          ),
          const Icon(Icons.expand_more_rounded, size: 18),
        ],
      ),
    );
  }
}

class _DayHeading extends StatelessWidget {
  const _DayHeading(this.label);

  final String label;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(top: 18, bottom: 8),
      child: Text(label, style: Theme.of(context).textTheme.labelLarge),
    );
  }
}

class _LiveTransactionTile extends StatelessWidget {
  const _LiveTransactionTile({
    required this.item,
    required this.icon,
    required this.onTap,
    this.onLongPress,
    this.selected = false,
    this.planned = false,
  });

  /// Kommt erst noch: ausgegraut, antippen zum Ändern.
  final bool planned;

  final Map<String, dynamic> item;
  final IconData? icon;
  final VoidCallback? onTap;
  final VoidCallback? onLongPress;
  final bool selected;

  @override
  Widget build(BuildContext context) {
    final amountValue = item['amount_cents'];
    final cents = amountValue is int ? amountValue : 0;
    final category = item['category'];
    final categoryName = category is Map ? category['name']?.toString() : null;
    final counterparty = item['counterparty']?.toString() ?? '';
    final purpose = item['purpose']?.toString() ?? '';
    final title = counterparty.isNotEmpty
        ? counterparty
        : purpose.isNotEmpty
        ? purpose
        : 'Buchung';
    final detail = <String>[
      if (item['overdue'] == true) 'schon fällig',
      if (categoryName != null && categoryName.isNotEmpty) categoryName,
      if (item['account_name'] is String) item['account_name'] as String,
      if (item['receipt_count'] is int && item['receipt_count'] as int > 0)
        item['receipt_count'] == 1
            ? 'Beleg'
            : '${item['receipt_count']} Belege',
    ].join(' · ');

    return EntryRow(
      title: title,
      detail: detail.isEmpty ? (planned ? 'Geplant' : 'Buchung') : detail,
      amount: formatSignedEuro(cents / 100),
      positive: cents > 0,
      badge: item['manual'] == true ? 'von Hand' : null,
      onTap: onTap,
      onLongPress: onLongPress,
      selected: selected,
      faded: planned,
      icon: icon,
    );
  }
}

class _EmptyState extends StatelessWidget {
  const _EmptyState(this.message);

  final String message;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 24),
      child: Center(
        child: Text(
          message,
          textAlign: TextAlign.center,
          style: Theme.of(context).textTheme.bodyMedium,
        ),
      ),
    );
  }
}

/// Die letzten zwei Jahre als 'YYYY-MM', der laufende Monat zuerst.
List<String> recentMonths(DateTime now, {int count = 24}) => [
  for (var i = 0; i < count; i++)
    () {
      final month = DateTime(now.year, now.month - i);
      return '${month.year}-${month.month.toString().padLeft(2, '0')}';
    }(),
];

/// Häufige Filter mit einem Tipp statt über das Filterfenster; ein zweiter Tipp
/// hebt sie wieder auf.
class _QuickFilters extends StatelessWidget {
  const _QuickFilters({required this.controller});

  final MobileConnectionController controller;

  @override
  Widget build(BuildContext context) {
    final now = DateTime.now();
    final thisMonth = '${now.year}-${now.month.toString().padLeft(2, '0')}';
    final last = DateTime(now.year, now.month - 1);
    final lastMonth = '${last.year}-${last.month.toString().padLeft(2, '0')}';
    final month = controller.filterMonth;
    final kind = controller.filterKind;
    final triage = controller.canTriage && controller.triageTotal > 0;
    Widget chip(String label, bool selected, VoidCallback onTap) => Padding(
      padding: const EdgeInsets.only(right: 8),
      child: FilterChip(
        label: Text(label),
        selected: selected,
        showCheckmark: false,
        onSelected: (_) => onTap(),
      ),
    );
    return SingleChildScrollView(
      scrollDirection: Axis.horizontal,
      child: Row(
        children: [
          if (triage)
            Padding(
              padding: const EdgeInsets.only(right: 8),
              child: ActionChip(
                avatar: const Icon(Icons.rule_folder_outlined, size: 18),
                label: Text('${controller.triageTotal} zuordnen'),
                onPressed: () => Navigator.of(context).push<void>(
                  MaterialPageRoute(
                    builder: (_) => TriagePage(controller: controller),
                  ),
                ),
              ),
            ),
          chip(
            'Diesen Monat',
            month == thisMonth,
            () => controller.setTransactionMonth(
              month == thisMonth ? null : thisMonth,
            ),
          ),
          chip(
            'Letzten Monat',
            month == lastMonth,
            () => controller.setTransactionMonth(
              month == lastMonth ? null : lastMonth,
            ),
          ),
          if (controller.canSearchTransactions) ...[
            chip(
              'Ausgaben',
              kind == 'out',
              () => controller.setTransactionKind(kind == 'out' ? null : 'out'),
            ),
            chip(
              'Einnahmen',
              kind == 'in',
              () => controller.setTransactionKind(kind == 'in' ? null : 'in'),
            ),
          ],
        ],
      ),
    );
  }
}
