import 'package:material_ui/material_ui.dart';

import '../../core/formatting.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/widgets/klar_widgets.dart';

/// Die Steuerarten des Servers in seiner Reihenfolge.
const taxKinds = {
  'handwerker': 'Handwerkerleistung',
  'haushaltsnah': 'Haushaltsnahe Dienstleistung',
  'arbeitsmittel': 'Arbeitsmittel und Werbungskosten',
  'spende': 'Spende',
  'versicherung': 'Versicherung und Vorsorge',
  'gesundheit': 'Krankheitskosten',
  'kinder': 'Kinderbetreuung',
  'sonstiges': 'Sonstiges',
};

class _Suggestion {
  _Suggestion(Map<String, dynamic> json)
    : kind = json['kind'] as String,
      payee = json['payee'] as String,
      reason = json['reason'] as String? ?? '',
      lastDate = json['last_date'] as String? ?? '',
      count = json['count'] as int,
      totalCents = json['total_cents'] as int,
      ids = (json['ids'] as List).cast<int>();

  String kind;
  final String payee;
  final String reason;
  final String lastDate;
  final int count;
  final int totalCents;
  final List<int> ids;
  bool selected = false;
}

/// Ausgaben, die für die Steuererklärung zählen könnten: ankreuzen, Art anpassen und
/// zusammen übernehmen. Anfangs ist nichts angekreuzt.
class TaxSuggestionsPage extends StatefulWidget {
  const TaxSuggestionsPage({
    required this.controller,
    required this.year,
    super.key,
  });

  final MobileConnectionController controller;
  final int year;

  @override
  State<TaxSuggestionsPage> createState() => _TaxSuggestionsPageState();
}

class _TaxSuggestionsPageState extends State<TaxSuggestionsPage> {
  List<_Suggestion>? _items;
  String? _error;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final result = await widget.controller.request(
      'GET',
      '/api/v1/tax/suggestions',
      query: {'year': '${widget.year}'},
    );
    if (!mounted) return;
    final items = result.data?['items'];
    setState(() {
      _error = result.error;
      if (items is List) {
        _items = items
            .whereType<Map>()
            .map((item) => _Suggestion(Map<String, dynamic>.from(item)))
            .toList();
      }
    });
  }

  Future<void> _accept() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    final byKind = <String, List<int>>{};
    for (final item in _items!.where((item) => item.selected)) {
      byKind.putIfAbsent(item.kind, () => []).addAll(item.ids);
    }
    var updated = 0;
    String? error;
    for (final MapEntry(key: kind, value: ids) in byKind.entries) {
      for (var at = 0; at < ids.length && error == null; at += 500) {
        final result = await widget.controller.request(
          'POST',
          '/api/v1/tax/suggestions/accept',
          body: {'ids': ids.skip(at).take(500).toList(), 'kind': kind},
        );
        error = result.error;
        updated += result.data?['updated'] as int? ?? 0;
      }
    }
    if (updated > 0) await widget.controller.loadFinancialData();
    if (!mounted) return;
    ScaffoldMessenger.of(
      context,
    ).showSnackBar(SnackBar(content: Text('${_entries(updated)} übernommen')));
    await _load();
    if (!mounted) return;
    setState(() {
      _busy = false;
      _error = error ?? _error;
    });
  }

  Future<void> _dismiss(_Suggestion item, {bool dismissed = true}) async {
    setState(() => _busy = true);
    final result = await widget.controller.request(
      'POST',
      '/api/v1/tax/suggestions/dismiss',
      body: {'payee': item.payee, 'dismissed': dismissed},
    );
    if (!mounted) return;
    setState(() {
      _busy = false;
      _error = result.error;
      if (result.error == null && dismissed) {
        _items!.removeWhere((other) => other.payee == item.payee);
      }
    });
    if (result.error != null) return;
    if (!dismissed) return _load();
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text('${item.payee} wird nicht mehr vorgeschlagen'),
        action: SnackBarAction(
          label: 'Rückgängig',
          onPressed: () {
            if (mounted) _dismiss(item, dismissed: false);
          },
        ),
      ),
    );
  }

  static String _entries(int count) =>
      count == 1 ? '1 Buchung' : '$count Buchungen';

  Widget _tile(_Suggestion item) {
    final textTheme = Theme.of(context).textTheme;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        CheckboxListTile(
          contentPadding: EdgeInsets.zero,
          controlAffinity: ListTileControlAffinity.leading,
          value: item.selected,
          onChanged: _busy
              ? null
              : (value) => setState(() => item.selected = value ?? false),
          title: Text(item.payee, style: textTheme.titleMedium),
          subtitle: Text(
            '${_entries(item.count)}, zuletzt ${formatShortDate(item.lastDate)}. '
            '${item.reason}.',
            style: textTheme.bodySmall,
          ),
          secondary: Text(
            formatEuro(item.totalCents / 100),
            style: textTheme.titleMedium,
          ),
        ),
        Padding(
          padding: const EdgeInsets.only(left: 48),
          child: Wrap(
            spacing: 8,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              PopupMenuButton<String>(
                enabled: !_busy,
                tooltip: 'Steuerart ändern',
                onSelected: (kind) => setState(() => item.kind = kind),
                itemBuilder: (_) => [
                  for (final entry in taxKinds.entries)
                    PopupMenuItem(value: entry.key, child: Text(entry.value)),
                ],
                child: Padding(
                  padding: const EdgeInsets.symmetric(vertical: 12),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Flexible(child: Text(taxKinds[item.kind] ?? item.kind)),
                      const Icon(Icons.arrow_drop_down_rounded),
                    ],
                  ),
                ),
              ),
              TextButton(
                onPressed: _busy ? null : () => _dismiss(item),
                child: const Text('Nicht mehr vorschlagen'),
              ),
            ],
          ),
        ),
        const Divider(),
      ],
    );
  }

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final items = _items;
    final count = (items ?? const <_Suggestion>[])
        .where((item) => item.selected)
        .fold(0, (sum, item) => sum + item.count);
    final all = items != null && items.every((item) => item.selected);
    return Scaffold(
      appBar: AppBar(title: Text('Vorschläge für ${widget.year}')),
      bottomNavigationBar: items == null || items.isEmpty
          ? null
          : SafeArea(
              minimum: const EdgeInsets.fromLTRB(20, 8, 20, 12),
              child: FilledButton(
                onPressed: _busy || count == 0 ? null : _accept,
                child: Text(
                  count == 0 ? 'Übernehmen' : '${_entries(count)} übernehmen',
                ),
              ),
            ),
      body: SafeArea(
        child: items == null && _error == null
            ? const Center(child: CircularProgressIndicator())
            : ListView(
                padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
                children: [
                  Text(
                    'Diese Ausgaben könnten für die Steuererklärung zählen. Ob '
                    'sie es tun, entscheidest du. Bei Handwerkern zählt nur der '
                    'Lohnanteil auf der Rechnung.',
                    style: textTheme.bodyMedium,
                  ),
                  if (_error != null) ...[
                    const SizedBox(height: 10),
                    Text(_error!, style: textTheme.bodyMedium),
                  ],
                  if (items != null && items.isEmpty)
                    const QuietMessage('Keine weiteren Vorschläge.'),
                  if (items != null && items.isNotEmpty) ...[
                    Align(
                      alignment: Alignment.centerLeft,
                      child: TextButton(
                        onPressed: _busy
                            ? null
                            : () => setState(() {
                                for (final item in items) {
                                  item.selected = !all;
                                }
                              }),
                        child: Text(all ? 'Keine auswählen' : 'Alle auswählen'),
                      ),
                    ),
                    for (final item in items) _tile(item),
                  ],
                ],
              ),
      ),
    );
  }
}
