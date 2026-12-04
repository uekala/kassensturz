import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/formatting.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/networking/mobile_models.dart';

/// Höchstens so viele Teile nimmt der Server an.
const maxSplitParts = 10;

/// Verteilt eine Buchung auf mehrere Kategorien, etwa einen Einkauf auf
/// Lebensmittel und Drogerie. Was keinem Teil gehört, bleibt bei der Kategorie
/// der Buchung.
class SplitSection extends StatefulWidget {
  const SplitSection({
    required this.controller,
    required this.transactionId,
    super.key,
  });

  final MobileConnectionController controller;
  final int transactionId;

  @override
  State<SplitSection> createState() => _SplitSectionState();
}

class _SplitSectionState extends State<SplitSection> {
  Map<String, dynamic>? _data;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final result = await widget.controller.loadSplits(widget.transactionId);
    if (!mounted) return;
    setState(() => _data = result.data);
  }

  Future<void> _edit() async {
    final data = _data;
    if (data == null) return;
    final saved = await showModalBottomSheet<Map<String, dynamic>>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (_) => SplitSheet(
        controller: widget.controller,
        transactionId: widget.transactionId,
        data: data,
      ),
    );
    if (saved != null && mounted) setState(() => _data = saved);
  }

  @override
  Widget build(BuildContext context) {
    final data = _data;
    if (data == null) return const SizedBox.shrink();
    final textTheme = Theme.of(context).textTheme;
    final parts = splitParts(data);
    if (parts.isEmpty) {
      return Align(
        alignment: Alignment.centerLeft,
        child: TextButton.icon(
          onPressed: _edit,
          icon: const Icon(Icons.call_split_rounded, size: 18),
          label: const Text('Auf mehrere Kategorien aufteilen'),
        ),
      );
    }
    return Padding(
      padding: const EdgeInsets.only(top: 12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('Aufgeteilt', style: textTheme.labelMedium),
          const SizedBox(height: 4),
          for (final line in splitLines(data))
            Text(line, style: textTheme.bodyMedium),
          const SizedBox(height: 4),
          OutlinedButton.icon(
            onPressed: _edit,
            icon: const Icon(Icons.call_split_rounded, size: 18),
            label: const Text('Aufteilung ändern'),
          ),
        ],
      ),
    );
  }
}

/// Die Teile einer Aufteilung, wie der Server sie schickt.
List<Map<String, dynamic>> splitParts(Map<String, dynamic> data) {
  final parts = data['splits'];
  if (parts is! List) return const [];
  return parts.whereType<Map>().map(Map<String, dynamic>.from).toList();
}

String _categoryName(Object? category, String fallback) =>
    category is Map && category['name'] is String
    ? category['name'] as String
    : fallback;

/// Eine Zeile je Teil und eine für den Rest, als Betrag ohne Vorzeichen.
List<String> splitLines(Map<String, dynamic> data) {
  final lines = <String>[
    for (final part in splitParts(data))
      '${_categoryName(part['category'], 'Ohne Kategorie')}: '
          '${formatEuro(((part['amount_cents'] as int?) ?? 0).abs() / 100)}',
  ];
  final rest = data['rest_cents'];
  if (rest is int && rest != 0) {
    lines.add(
      'Rest bei ${_categoryName(data['category'], 'der Buchung')}: '
      '${formatEuro(rest.abs() / 100)}',
    );
  }
  return lines;
}

class _Part {
  _Part({this.category, String amount = ''})
    : amount = TextEditingController(text: amount);

  ServerCategory? category;
  final TextEditingController amount;
}

/// Die Teile einer Buchung bearbeiten: je Teil Kategorie und Betrag.
class SplitSheet extends StatefulWidget {
  const SplitSheet({
    required this.controller,
    required this.transactionId,
    required this.data,
    super.key,
  });

  final MobileConnectionController controller;
  final int transactionId;
  final Map<String, dynamic> data;

  @override
  State<SplitSheet> createState() => _SplitSheetState();
}

class _SplitSheetState extends State<SplitSheet> {
  final _parts = <_Part>[];
  bool _saving = false;
  String? _error;

  int get _total => ((widget.data['amount_cents'] as int?) ?? 0).abs();

  @override
  void initState() {
    super.initState();
    final byId = {for (final c in widget.controller.categories) c.id: c};
    for (final part in splitParts(widget.data)) {
      final category = part['category'];
      final cents = ((part['amount_cents'] as int?) ?? 0).abs();
      _parts.add(
        _Part(
          category: category is Map ? byId[category['id']] : null,
          amount: formatAmountInput(cents),
        ),
      );
    }
    if (_parts.isEmpty) _parts.add(_Part());
  }

  @override
  void dispose() {
    for (final part in _parts) {
      part.amount.dispose();
    }
    super.dispose();
  }

  int _sum() => _parts.fold(
    0,
    (sum, part) => sum + (parseAmountToCents(part.amount.text) ?? 0),
  );

  Future<void> _pickCategory(_Part part) async {
    const order = {'expense': 0, 'income': 1, 'transfer': 2};
    final categories = [...widget.controller.categories]
      ..sort((a, b) => (order[a.kind] ?? 3).compareTo(order[b.kind] ?? 3));
    final picked = await showDialog<ServerCategory>(
      context: context,
      builder: (dialogContext) => SimpleDialog(
        title: const Text('Kategorie'),
        children: [
          for (final category in categories)
            SimpleDialogOption(
              onPressed: () => Navigator.of(dialogContext).pop(category),
              child: Text(
                category.parentId == null
                    ? category.name
                    : '   ${category.name}',
              ),
            ),
        ],
      ),
    );
    if (picked != null && mounted) setState(() => part.category = picked);
  }

  void _remove(_Part part) {
    setState(() {
      _parts.remove(part);
      part.amount.dispose();
      if (_parts.isEmpty) _parts.add(_Part());
    });
  }

  Future<void> _save({bool clear = false}) async {
    final sign = ((widget.data['amount_cents'] as int?) ?? 0) < 0 ? -1 : 1;
    final parts = <({int categoryId, int amountCents})>[];
    if (!clear) {
      for (final part in _parts) {
        final text = part.amount.text.trim();
        if (text.isEmpty && part.category == null) continue;
        final cents = parseAmountToCents(text);
        final category = part.category;
        if (cents == null) {
          setState(
            () => _error = 'Bitte für jeden Teil einen Betrag eingeben.',
          );
          return;
        }
        if (category == null) {
          setState(
            () => _error = 'Bitte für jeden Teil eine Kategorie wählen.',
          );
          return;
        }
        parts.add((categoryId: category.id, amountCents: sign * cents));
      }
      if (_sum() > _total) {
        setState(
          () => _error =
              'Die Teile sind zusammen mehr als die Buchung '
              '(${formatEuro(_total / 100)}).',
        );
        return;
      }
    }
    setState(() {
      _saving = true;
      _error = null;
    });
    final navigator = Navigator.of(context);
    final result = await widget.controller.saveSplits(
      widget.transactionId,
      parts,
    );
    if (!mounted) return;
    if (result.error != null) {
      setState(() {
        _saving = false;
        _error = result.error;
      });
      return;
    }
    navigator.pop(result.data);
  }

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final klar = KlarColors.of(context);
    final rest = _total - _sum();
    final hadParts = splitParts(widget.data).isNotEmpty;
    final restName = _categoryName(widget.data['category'], 'der Buchung');
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text('Aufteilen', style: textTheme.titleLarge),
            const SizedBox(height: 4),
            Text(
              'Buchung über ${formatEuro(_total / 100)}. Was keinem Teil '
              'gehört, bleibt bei $restName.',
              style: textTheme.bodySmall,
            ),
            const SizedBox(height: 12),
            for (final part in _parts)
              Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: Row(
                  children: [
                    Expanded(
                      flex: 3,
                      child: OutlinedButton(
                        onPressed: _saving ? null : () => _pickCategory(part),
                        child: Text(
                          part.category?.name ?? 'Kategorie',
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      flex: 2,
                      child: TextField(
                        controller: part.amount,
                        enabled: !_saving,
                        keyboardType: const TextInputType.numberWithOptions(
                          decimal: true,
                        ),
                        onChanged: (_) => setState(() {}),
                        decoration: const InputDecoration(
                          labelText: 'Betrag',
                          suffixText: '€',
                        ),
                      ),
                    ),
                    IconButton(
                      tooltip: 'Teil entfernen',
                      onPressed: _saving ? null : () => _remove(part),
                      icon: const Icon(Icons.close_rounded),
                    ),
                  ],
                ),
              ),
            if (_parts.length < maxSplitParts)
              Align(
                alignment: Alignment.centerLeft,
                child: TextButton.icon(
                  onPressed: _saving
                      ? null
                      : () => setState(() => _parts.add(_Part())),
                  icon: const Icon(Icons.add_rounded, size: 18),
                  label: const Text('Teil hinzufügen'),
                ),
              ),
            const SizedBox(height: 6),
            Text(
              rest >= 0
                  ? 'Rest bei $restName: ${formatEuro(rest / 100)}'
                  : '${formatEuro(-rest / 100)} zu viel verteilt',
              style: textTheme.bodyMedium?.copyWith(
                color: rest < 0 ? klar.warn : null,
              ),
            ),
            if (_error != null) ...[
              const SizedBox(height: 10),
              Text(
                _error!,
                style: textTheme.bodySmall?.copyWith(color: klar.warn),
              ),
            ],
            const SizedBox(height: 16),
            FilledButton(
              onPressed: _saving ? null : _save,
              child: Text(_saving ? 'Wird gespeichert …' : 'Speichern'),
            ),
            if (hadParts) ...[
              const SizedBox(height: 8),
              TextButton(
                onPressed: _saving ? null : () => _save(clear: true),
                child: const Text('Aufteilung entfernen'),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

/// Ein Betrag in Cent als Eingabetext, etwa `12,50`.
String formatAmountInput(int cents) {
  final euros = cents ~/ 100;
  final rest = (cents % 100).toString().padLeft(2, '0');
  return '$euros,$rest';
}
