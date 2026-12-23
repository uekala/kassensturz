import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/formatting.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/networking/mobile_models.dart';
import '../../core/widgets/klar_widgets.dart';

int _int(Object? value) => value is int ? value : 0;

/// Kassenbon nach Artikeln aufteilen: Der Server liest den Beleg der Buchung,
/// hier bekommt jeder Artikel seine Kategorie. Gibt true zurück, wenn
/// gespeichert wurde.
class ReceiptItemsPage extends StatefulWidget {
  const ReceiptItemsPage({
    required this.controller,
    required this.transactionId,
    super.key,
  });

  final MobileConnectionController controller;
  final int transactionId;

  @override
  State<ReceiptItemsPage> createState() => _ReceiptItemsPageState();
}

class _ReceiptItemsPageState extends State<ReceiptItemsPage> {
  Map<String, dynamic>? _data;
  List<Map<String, dynamic>> _items = const [];
  String? _error;
  bool _busy = false;

  Object? get _ownId => (_data?['category'] as Map?)?['id'];
  String get _ownName =>
      (_data?['category'] as Map?)?['name'] as String? ?? 'der Buchung';
  int get _total => _int(_data?['amount_cents']).abs();

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final result = await widget.controller.readOnce(
      (api) => api.receiptItems(widget.transactionId),
    );
    if (!mounted) return;
    setState(() {
      _error = result.error;
      _data = result.data;
      _items = [
        for (final item
            in (result.data?['items'] as List? ?? const []).whereType<Map>())
          {
            ...Map<String, dynamic>.from(item),
            if (item['category_id'] == _ownId) 'category_id': null,
          },
      ];
    });
  }

  String _categoryName(int id) {
    for (final category in widget.controller.categories) {
      if (category.id == id) return category.name;
    }
    return 'Andere Kategorie';
  }

  Future<void> _edit(int index) async {
    final item = await showModalBottomSheet<Map<String, dynamic>>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (context) => Padding(
        padding: EdgeInsets.only(
          bottom: MediaQuery.viewInsetsOf(context).bottom,
        ),
        child: _ItemSheet(
          item: _items[index],
          ownName: _ownName,
          categories: [
            for (final category in widget.controller.categories)
              if (category.kind == 'expense') category,
          ],
        ),
      ),
    );
    if (item != null && mounted) setState(() => _items[index] = item);
  }

  Future<void> _save() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    final navigator = Navigator.of(context);
    final messenger = ScaffoldMessenger.maybeOf(context);
    final result = await widget.controller.request(
      'PUT',
      '/api/v1/transactions/${widget.transactionId}/receipt-items',
      body: {
        'items': [
          for (final item in _items)
            {
              'name': item['name'],
              'cents': item['cents'],
              'category_id': item['category_id'],
            },
        ],
      },
      reload: true,
    );
    if (!mounted) return;
    if (result.error != null) {
      setState(() {
        _busy = false;
        _error = result.error;
      });
      return;
    }
    navigator.pop(true);
    messenger?.showSnackBar(
      const SnackBar(content: Text('Buchung aufgeteilt.')),
    );
  }

  @override
  Widget build(BuildContext context) {
    final data = _data;
    return Scaffold(
      appBar: AppBar(title: const Text('Nach Artikeln aufteilen')),
      body: SafeArea(
        child: data == null
            ? Center(
                child: Padding(
                  padding: const EdgeInsets.all(24),
                  child: _error != null
                      ? Text(_error!, textAlign: TextAlign.center)
                      : const Column(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            CircularProgressIndicator(),
                            SizedBox(height: 14),
                            Text('Der Bon wird gelesen …'),
                          ],
                        ),
                ),
              )
            : ListView(
                padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
                children: _content(context, data),
              ),
      ),
    );
  }

  List<Widget> _content(BuildContext context, Map<String, dynamic> data) {
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    final read = _items.fold(0, (sum, item) => sum + _int(item['cents']));
    final groups = <int, int>{};
    for (final item in _items) {
      if (item['category_id'] case final int id) {
        groups[id] = (groups[id] ?? 0) + _int(item['cents']);
      }
    }
    final rest = _total - groups.values.fold(0, (a, b) => a + b);
    return [
      Text(
        read == _total
            ? 'Alle Artikel gelesen, zusammen ${formatEuro(_total / 100)}.'
            : 'Gelesen sind Artikel für ${formatEuro(read / 100)}, gebucht '
                  'sind ${formatEuro(_total / 100)}. Prüf die Beträge; was '
                  'fehlt, bleibt bei $_ownName.',
        style: textTheme.bodyMedium,
      ),
      if (data['has_splits'] == true) ...[
        const SizedBox(height: 4),
        Text(
          'Speichern ersetzt die jetzige Aufteilung.',
          style: textTheme.bodySmall,
        ),
      ],
      const SizedBox(height: 8),
      for (final (index, item) in _items.indexed)
        ListTile(
          contentPadding: EdgeInsets.zero,
          title: Text(
            '${item['name']}'.isEmpty ? 'Artikel' : '${item['name']}',
          ),
          subtitle: Text(
            item['category_id'] is int
                ? _categoryName(item['category_id'] as int)
                : 'Bleibt bei $_ownName',
            style: item['category_id'] is int
                ? TextStyle(color: klar.brand, fontWeight: FontWeight.w600)
                : null,
          ),
          trailing: Text(
            formatEuro(_int(item['cents']) / 100),
            style: textTheme.titleMedium,
          ),
          onTap: _busy ? null : () => _edit(index),
        ),
      const SizedBox(height: 14),
      const SectionTitle('Ergebnis'),
      const SizedBox(height: 4),
      for (final (name, cents) in [
        for (final entry in groups.entries)
          (_categoryName(entry.key), entry.value),
        (_ownName, rest),
      ])
        Padding(
          padding: const EdgeInsets.symmetric(vertical: 5),
          child: Row(
            children: [
              Expanded(child: Text(name, style: textTheme.bodyLarge)),
              Text(
                formatEuro(cents / 100),
                style: textTheme.titleMedium?.copyWith(
                  color: cents < 0 ? klar.warn : null,
                ),
              ),
            ],
          ),
        ),
      if (_error != null) ...[
        const SizedBox(height: 8),
        Text(_error!, style: TextStyle(color: klar.warn)),
      ],
      const SizedBox(height: 14),
      FilledButton(
        onPressed: _busy ? null : _save,
        child: Text(_busy ? 'Wird gespeichert …' : 'Aufteilen'),
      ),
      const SizedBox(height: 8),
      Text(
        'Kassensturz merkt sich die Kategorie je Artikel für den nächsten Bon.',
        style: textTheme.bodySmall,
      ),
    ];
  }
}

class _ItemSheet extends StatefulWidget {
  const _ItemSheet({
    required this.item,
    required this.ownName,
    required this.categories,
  });

  final Map<String, dynamic> item;
  final String ownName;
  final List<ServerCategory> categories;

  @override
  State<_ItemSheet> createState() => _ItemSheetState();
}

class _ItemSheetState extends State<_ItemSheet> {
  late int? _category =
      widget.categories.any((c) => c.id == widget.item['category_id'])
      ? widget.item['category_id'] as int
      : null;
  late final _amount = TextEditingController(
    text: (_int(widget.item['cents']).abs() / 100)
        .toStringAsFixed(2)
        .replaceAll('.', ','),
  );
  String? _error;

  @override
  void dispose() {
    _amount.dispose();
    super.dispose();
  }

  void _save() {
    final cents = parseAmountToCents(_amount.text);
    if (cents == null) {
      setState(() => _error = 'Bitte gib einen Betrag ein.');
      return;
    }
    Navigator.of(context).pop({
      ...widget.item,
      // Leergut und einzelne Rabatte bleiben ein Abzug.
      'cents': _int(widget.item['cents']) < 0 ? -cents : cents,
      'category_id': _category,
    });
  }

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    return SafeArea(
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text('${widget.item['name']}', style: textTheme.titleLarge),
            const SizedBox(height: 12),
            DropdownButtonFormField<int?>(
              initialValue: _category,
              isExpanded: true,
              decoration: const InputDecoration(labelText: 'Kategorie'),
              items: [
                DropdownMenuItem(child: Text('Bleibt bei ${widget.ownName}')),
                for (final category in widget.categories)
                  DropdownMenuItem(
                    value: category.id,
                    child: Text(
                      category.parentId == null
                          ? category.name
                          : '   ${category.name}',
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
              ],
              onChanged: (value) => setState(() => _category = value),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: _amount,
              keyboardType: const TextInputType.numberWithOptions(
                decimal: true,
              ),
              decoration: InputDecoration(
                labelText: _int(widget.item['cents']) < 0 ? 'Abzug' : 'Betrag',
                suffixText: '€',
                errorText: _error,
              ),
            ),
            const SizedBox(height: 16),
            FilledButton(onPressed: _save, child: const Text('Übernehmen')),
          ],
        ),
      ),
    );
  }
}
