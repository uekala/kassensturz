import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/formatting.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/networking/mobile_models.dart';
import '../../core/widgets/klar_widgets.dart';
import '../transactions/payee_category.dart';

/// Sortiert Umsätze ohne echte Kategorie nacheinander: eine Karte, ein Tippen auf
/// eine Kategorie, nächste Karte. Der Server lernt aus jeder Wahl.
class TriagePage extends StatefulWidget {
  const TriagePage({required this.controller, super.key});

  final MobileConnectionController controller;

  @override
  State<TriagePage> createState() => _TriagePageState();
}

class _TriagePageState extends State<TriagePage> {
  List<ServerTransaction> _items = const [];
  final _skipped = <int>{};
  int _total = 0;
  int _sorted = 0;
  bool _loading = true;
  bool _saving = false;
  String? _error;
  String? _lastResult;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final result = await widget.controller.loadTriage();
    if (!mounted) return;
    setState(() {
      _loading = false;
      _error = result.error;
      if (result.error == null) {
        _items = result.items;
        _total = result.total;
      }
    });
  }

  ServerTransaction? get _current {
    for (final item in _items) {
      if (!_skipped.contains(item.id)) return item;
    }
    return null;
  }

  Future<void> _assign(ServerTransaction transaction, ServerCategory to) async {
    if (_saving) return;
    setState(() {
      _saving = true;
      _error = null;
    });
    final failure = await widget.controller.updateTransaction(transaction.id, {
      'category_id': to.id,
    });
    if (!mounted) return;
    if (failure != null) {
      setState(() {
        _saving = false;
        _error = failure;
      });
      return;
    }
    final also = widget.controller.lastAlsoChanged;
    _sorted += 1 + also;
    _lastResult = switch (also) {
      0 => '${to.name} gemerkt.',
      1 => '${to.name} gemerkt, eine ähnliche Buchung gleich mit.',
      _ => '${to.name} gemerkt, $also ähnliche Buchungen gleich mit.',
    };
    // Ähnliche Einträge sind mitgewandert, deshalb wird die Liste neu gelesen.
    await _load();
    if (mounted) setState(() => _saving = false);
  }

  /// Langes Drücken: alle Buchungen dieses Empfängers, auch schon zugeordnete.
  Future<void> _assignPayee(ServerTransaction transaction, int to) async {
    if (_saving) return;
    setState(() {
      _saving = true;
      _error = null;
    });
    final result = await assignPayeeCategory(
      context,
      widget.controller,
      transactionId: transaction.id,
      categoryId: to,
    );
    if (!mounted) return;
    _sorted += result.changed;
    _lastResult = result.error == null ? result.message : null;
    await _load();
    if (!mounted) return;
    setState(() {
      _saving = false;
      _error = result.error ?? _error;
    });
  }

  List<ServerTransaction> get _hinted => [
    for (final item in _items)
      if (item.suggestedCategoryId != null && !_skipped.contains(item.id)) item,
  ];

  Future<void> _acceptAll() async {
    if (_saving) return;
    final ids = [for (final item in _hinted) item.id];
    if (ids.isEmpty) return;
    setState(() {
      _saving = true;
      _error = null;
    });
    final result = await widget.controller.acceptTriageSuggestions(ids);
    if (!mounted) return;
    if (result.error != null) {
      setState(() {
        _saving = false;
        _error = result.error;
      });
      return;
    }
    _sorted += result.sorted;
    _lastResult = result.sorted == 1
        ? 'Ein Vorschlag übernommen.'
        : '${result.sorted} Buchungen nach Vorschlag zugeordnet.';
    await _load();
    if (mounted) setState(() => _saving = false);
  }

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    final current = _current;
    final left = _total - _skipped.length;

    Widget body;
    if (_loading) {
      body = const Center(child: CircularProgressIndicator());
    } else if (current == null) {
      body = ListView(
        padding: const EdgeInsets.fromLTRB(20, 24, 20, 32),
        children: [
          Text(
            _error ??
                (_skipped.isEmpty
                    ? 'Alles zugeordnet.'
                    : 'Bis auf die übersprungenen ist alles zugeordnet.'),
            style: textTheme.headlineSmall,
          ),
          if (_sorted > 0) ...[
            const SizedBox(height: 8),
            Text(
              _sorted == 1
                  ? 'Eine Buchung hat jetzt eine Kategorie.'
                  : '$_sorted Buchungen haben jetzt eine Kategorie.',
              style: textTheme.bodyLarge,
            ),
          ],
          const SizedBox(height: 20),
          FilledButton(
            onPressed: () => Navigator.of(context).pop(),
            child: const Text('Fertig'),
          ),
        ],
      );
    } else {
      final income = current.amountCents > 0;
      // Umbuchung steht vorn: Sie passt bei Ausgaben wie Einnahmen und ginge am
      // Ende der langen Liste unter.
      final choices = [
        for (final kind in ['transfer', income ? 'income' : 'expense'])
          for (final category in widget.controller.categories)
            if (category.kind == kind && category.id != current.categoryId)
              category,
      ];
      ServerCategory? suggested;
      for (final category in choices) {
        if (category.id == current.suggestedCategoryId) suggested = category;
      }
      final proposal = suggested;
      body = ListView(
        padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
        children: [
          Text(
            left == 1 ? 'Noch eine Buchung' : 'Noch $left Buchungen',
            style: textTheme.labelMedium,
          ),
          const SizedBox(height: 10),
          Container(
            padding: const EdgeInsets.all(18),
            decoration: BoxDecoration(
              color: klar.surface,
              borderRadius: BorderRadius.circular(18),
              border: Border.all(color: klar.ink, width: 1.5),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  current.counterparty?.isNotEmpty == true
                      ? current.counterparty!
                      : 'Ohne Namen',
                  style: textTheme.titleLarge,
                ),
                const SizedBox(height: 6),
                Text(
                  '${income ? '+' : ''}${formatEuro(current.amountCents / 100)}',
                  style: textTheme.headlineMedium,
                ),
                const SizedBox(height: 6),
                Text(
                  [
                    _germanDate(current.bookingDate),
                    if (current.accountName?.isNotEmpty == true)
                      current.accountName!,
                  ].join(' · '),
                  style: textTheme.bodyMedium,
                ),
                if (current.purpose?.isNotEmpty == true) ...[
                  const SizedBox(height: 8),
                  Text(
                    current.purpose!,
                    maxLines: 3,
                    overflow: TextOverflow.ellipsis,
                    style: textTheme.bodyMedium,
                  ),
                ],
              ],
            ),
          ),
          const SizedBox(height: 16),
          if (proposal != null) ...[
            FilledButton.icon(
              onPressed: _saving ? null : () => _assign(current, proposal),
              icon: const Icon(Icons.auto_awesome_rounded, size: 18),
              label: Text('Vorschlag: ${proposal.name}'),
            ),
            const SizedBox(height: 6),
            Text(
              'Ähnliche Empfänger hast du bisher so zugeordnet.',
              style: textTheme.bodySmall,
            ),
            const SizedBox(height: 14),
          ],
          if (widget.controller.canAcceptSuggestions && _hinted.length > 1) ...[
            OutlinedButton.icon(
              onPressed: _saving ? null : _acceptAll,
              icon: const Icon(Icons.done_all_rounded, size: 18),
              label: Text('Alle ${_hinted.length} Vorschläge übernehmen'),
            ),
            const SizedBox(height: 14),
          ],
          Text(
            proposal == null ? 'Wohin gehört das?' : 'Oder woanders hin?',
            style: textTheme.labelMedium,
          ),
          if (widget.controller.canAssignPayee) ...[
            const SizedBox(height: 4),
            Text(
              income
                  ? 'Lange drücken: gilt für alle Einnahmen von diesem Absender.'
                  : 'Lange drücken: gilt für alle Ausgaben bei diesem Empfänger.',
              style: textTheme.bodySmall,
            ),
          ],
          const SizedBox(height: 8),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              for (final category in choices)
                GestureDetector(
                  onLongPress: _saving || !widget.controller.canAssignPayee
                      ? null
                      : () => _assignPayee(current, category.id),
                  child: ActionChip(
                    label: Text(category.name),
                    onPressed: _saving
                        ? null
                        : () => _assign(current, category),
                  ),
                ),
            ],
          ),
          const SizedBox(height: 16),
          if (_saving)
            const Center(
              child: SizedBox(
                width: 20,
                height: 20,
                child: CircularProgressIndicator(strokeWidth: 2),
              ),
            )
          else
            TextButton(
              onPressed: () => setState(() {
                _skipped.add(current.id);
                _lastResult = null;
              }),
              child: const Text('Überspringen'),
            ),
          if (_lastResult != null && !_saving) ...[
            const SizedBox(height: 6),
            Text(_lastResult!, style: textTheme.bodyMedium),
          ],
          if (_error != null) ...[
            const SizedBox(height: 6),
            Text(_error!, style: TextStyle(color: klar.warn, fontSize: 13)),
          ],
          const SizedBox(height: 14),
          Text(
            'Kassensturz merkt sich die Wahl für diesen Empfänger und ordnet '
            'ähnliche Buchungen gleich mit zu, auch künftige.',
            style: textTheme.bodySmall,
          ),
        ],
      );
    }

    return Scaffold(
      appBar: AppBar(title: const Text('Zuordnen')),
      body: SafeArea(child: body),
    );
  }
}

String _germanDate(String iso) {
  final day = DateTime.tryParse(iso);
  if (day == null) return iso;
  return '${day.day.toString().padLeft(2, '0')}.'
      '${day.month.toString().padLeft(2, '0')}.${day.year}';
}

/// Aus den Ausgaben der letzten vollen Monate vorgeschlagene Budgets, einzeln
/// oder alle auf einmal anzunehmen.
class BudgetSuggestionsPage extends StatefulWidget {
  const BudgetSuggestionsPage({required this.controller, super.key});

  final MobileConnectionController controller;

  @override
  State<BudgetSuggestionsPage> createState() => _BudgetSuggestionsPageState();
}

class _BudgetSuggestionsPageState extends State<BudgetSuggestionsPage> {
  List<BudgetSuggestion> _items = const [];
  int _months = 0;
  bool _loading = true;
  bool _saving = false;
  String? _error;
  int _accepted = 0;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final result = await widget.controller.loadBudgetSuggestions();
    if (!mounted) return;
    setState(() {
      _loading = false;
      _error = result.error;
      _items = result.items;
      _months = result.months;
    });
  }

  Future<void> _accept(List<BudgetSuggestion> chosen) async {
    if (_saving) return;
    setState(() {
      _saving = true;
      _error = null;
    });
    // Senkungen zuerst: machen Platz, wenn mehrere Vorschläge nacheinander gespeichert werden.
    final ordered = [...chosen]
      ..sort(
        (a, b) => (a.suggestedCents - (a.currentCents ?? 0)).compareTo(
          b.suggestedCents - (b.currentCents ?? 0),
        ),
      );
    for (final suggestion in ordered) {
      final failure = await widget.controller.setBudget(
        suggestion.categoryId,
        suggestion.suggestedCents,
      );
      if (!mounted) return;
      if (failure != null) {
        setState(() {
          _saving = false;
          _error = failure;
        });
        return;
      }
      setState(() {
        _accepted += 1;
        _items = [
          for (final item in _items)
            if (item.categoryId != suggestion.categoryId) item,
        ];
      });
    }
    if (mounted) setState(() => _saving = false);
  }

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    final span = _months == 1
        ? 'des letzten vollen Monats'
        : 'der letzten $_months vollen Monate';
    return Scaffold(
      appBar: AppBar(title: const Text('Budgets vorschlagen')),
      body: SafeArea(
        child: _loading
            ? const Center(child: CircularProgressIndicator())
            : ListView(
                padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
                children: [
                  if (_error != null)
                    Text(
                      _error!,
                      style: TextStyle(color: klar.warn, fontSize: 13),
                    )
                  else if (_months == 0)
                    const QuietMessage(
                      'Für einen Vorschlag braucht Kassensturz mindestens '
                      'einen vollen Monat an Buchungen.',
                    )
                  else if (_items.isEmpty)
                    QuietMessage(
                      _accepted > 0
                          ? 'Übernommen. Deine Budgets passen jetzt zu deinen '
                                'Ausgaben.'
                          : 'Deine Budgets passen schon zu deinen Ausgaben.',
                    )
                  else ...[
                    Text(
                      'Aus den Ausgaben $span, aufgerundet. Buchungen in '
                      '„Sonstiges“ zählen nicht mit; ordne sie zuerst zu, '
                      'dann werden die Vorschläge genauer.',
                      style: textTheme.bodyMedium,
                    ),
                    const SizedBox(height: 14),
                    FilledButton(
                      onPressed: _saving ? null : () => _accept(_items),
                      child: Text(
                        _saving ? 'Wird übernommen …' : 'Alle übernehmen',
                      ),
                    ),
                    const SizedBox(height: 14),
                    for (final item in _items)
                      Padding(
                        padding: const EdgeInsets.only(bottom: 10),
                        child: Material(
                          color: klar.surface,
                          shape: RoundedRectangleBorder(
                            borderRadius: BorderRadius.circular(14),
                            side: BorderSide(color: klar.border, width: 1.5),
                          ),
                          child: Padding(
                            padding: const EdgeInsets.fromLTRB(16, 12, 8, 12),
                            child: Row(
                              children: [
                                Expanded(
                                  child: Column(
                                    crossAxisAlignment:
                                        CrossAxisAlignment.start,
                                    children: [
                                      Text(
                                        item.name,
                                        style: textTheme.titleMedium,
                                      ),
                                      const SizedBox(height: 2),
                                      Text(
                                        'Im Schnitt '
                                        '${formatEuro(item.averageCents / 100)}'
                                        '${item.currentCents == null ? ', bisher kein Budget' : ', bisher ${formatEuro(item.currentCents! / 100)}'}',
                                        style: textTheme.bodySmall,
                                      ),
                                    ],
                                  ),
                                ),
                                TextButton(
                                  onPressed: _saving
                                      ? null
                                      : () => _accept([item]),
                                  child: Text(
                                    formatEuro(item.suggestedCents / 100),
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ),
                      ),
                    Text(
                      'Tippe auf einen Betrag, um nur diesen zu übernehmen. '
                      'Ändern kannst du jedes Budget danach wie gewohnt.',
                      style: textTheme.bodySmall,
                    ),
                  ],
                ],
              ),
      ),
    );
  }
}
