import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/formatting.dart';
import '../../core/privacy.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/networking/mobile_models.dart';
import '../../core/widgets/klar_widgets.dart';

int _int(Object? value) => value is int ? value : 0;
double? _double(Object? value) => value is num ? value.toDouble() : null;

/// Stückzahl deutsch, ohne überflüssige Nullen: 12.5 → „12,5“, 0.00125 → „0,00125“.
String formatQuantity(double value) {
  var text = value.toStringAsFixed(8);
  text = text.replaceFirst(RegExp(r'0+$'), '').replaceFirst(RegExp(r'\.$'), '');
  final parts = text.split('.');
  final whole = parts[0].replaceAllMapped(
    RegExp(r'\B(?=(\d{3})+(?!\d))'),
    (_) => '.',
  );
  return parts.length > 1 ? '$whole,${parts[1]}' : whole;
}

/// Kurs je Stück: mindestens zwei, höchstens sechs Nachkommastellen.
String formatPrice(double value) {
  if (PrivacyMode.hidden.value) return PrivacyMode.hiddenAmount;
  var text = value.toStringAsFixed(6).replaceFirst(RegExp(r'0{1,4}$'), '');
  final parts = text.split('.');
  final whole = parts[0].replaceAllMapped(
    RegExp(r'\B(?=(\d{3})+(?!\d))'),
    (_) => '.',
  );
  text = '$whole,${parts[1]}';
  return '$text €';
}

/// Liest eine Stückzahl wie „12,5“ oder „0.00125“; null, wenn sie nicht größer als 0 ist.
double? parseQuantity(String input) {
  var text = input.trim().replaceAll(' ', '');
  if (text.contains(',')) text = text.replaceAll('.', '').replaceAll(',', '.');
  final value = double.tryParse(text);
  return value != null && value.isFinite && value > 0 ? value : null;
}

/// Öffnet die Positionen eines Depots.
Future<void> showHoldingsPage(
  BuildContext context, {
  required MobileConnectionController controller,
  required int accountId,
  required String name,
  VoidCallback? onEditValue,
}) => Navigator.of(context).push(
  MaterialPageRoute<void>(
    builder: (_) => HoldingsPage(
      controller: controller,
      accountId: accountId,
      name: name,
      onEditValue: onEditValue,
    ),
  ),
);

/// Die Positionen eines Depots: Wertpapiere, ETFs und Krypto mit Stückzahl, Kurs und
/// Wert. Von der Bank abgerufene Positionen lassen sich nur ansehen, von Hand
/// gepflegte auch ändern.
class HoldingsPage extends StatefulWidget {
  const HoldingsPage({
    required this.controller,
    required this.accountId,
    required this.name,
    this.onEditValue,
    super.key,
  });

  final MobileConnectionController controller;
  final int accountId;
  final String name;

  /// Den Wert von Hand eintragen, solange das Depot keine Positionen hat.
  final VoidCallback? onEditValue;

  @override
  State<HoldingsPage> createState() => _HoldingsPageState();
}

class _HoldingsPageState extends State<HoldingsPage> {
  Map<String, dynamic>? _data;
  String? _error;
  bool _fetching = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final result = await widget.controller.readOnce(
      (api) => api.holdings(widget.accountId),
    );
    if (!mounted) return;
    setState(() {
      if (result.data != null) _data = result.data;
      _error = result.error;
    });
  }

  List<Map<String, dynamic>> get _items {
    final items = _data?['items'];
    return items is List
        ? items.whereType<Map>().map(Map<String, dynamic>.from).toList()
        : const [];
  }

  Future<void> _add() async {
    final saved = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (context) => Padding(
        padding: EdgeInsets.only(
          bottom: MediaQuery.viewInsetsOf(context).bottom,
        ),
        child: HoldingSheet(
          controller: widget.controller,
          accountId: widget.accountId,
        ),
      ),
    );
    if (saved == true && mounted) await _load();
  }

  Future<void> _edit(Map<String, dynamic> item) async {
    final saved = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (context) => Padding(
        padding: EdgeInsets.only(
          bottom: MediaQuery.viewInsetsOf(context).bottom,
        ),
        child: HoldingSheet(
          controller: widget.controller,
          accountId: widget.accountId,
          item: item,
        ),
      ),
    );
    if (saved == true && mounted) await _load();
  }

  Future<void> _fetchPrices() async {
    setState(() => _fetching = true);
    final messenger = ScaffoldMessenger.maybeOf(context);
    final error = await widget.controller.refreshHoldingPrices();
    if (!mounted) return;
    setState(() => _fetching = false);
    if (error != null) {
      messenger?.showSnackBar(SnackBar(content: Text(error)));
      return;
    }
    await _load();
  }

  @override
  Widget build(BuildContext context) {
    final controller = widget.controller;
    final data = _data;
    final items = _items;
    final textTheme = Theme.of(context).textTheme;
    final klar = KlarColors.of(context);
    final manual = items.any(
      (i) => i['source'] == 'hand' || i['source'] == 'datei',
    );
    final gain = data?['gain_cents'];
    final cost = data?['cost_cents'];
    final pricesAt = data?['prices_at'];
    return Scaffold(
      appBar: AppBar(title: Text(widget.name)),
      floatingActionButton: controller.canEditHoldings
          ? FloatingActionButton.extended(
              onPressed: _add,
              icon: const Icon(Icons.add_rounded),
              label: const Text('Position hinzufügen'),
            )
          : null,
      body: RefreshIndicator(
        onRefresh: _load,
        child: ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: const EdgeInsets.fromLTRB(20, 8, 20, 96),
          children: [
            if (data == null && _error == null)
              const Padding(
                padding: EdgeInsets.only(top: 40),
                child: Center(child: CircularProgressIndicator()),
              )
            else if (data == null)
              QuietMessage(_error!)
            else if (items.isEmpty) ...[
              const SizedBox(height: 24),
              Text('Noch keine Positionen', style: textTheme.titleLarge),
              const SizedBox(height: 8),
              Text(
                'Bei einem Depot mit Bankabruf kommen die Positionen mit dem '
                'nächsten Abruf. Sonst trag sie hier ein: Wertpapier oder '
                'Kryptowährung suchen und die Stückzahl angeben. Den Kurs holt '
                'Kassensturz dann alle paar Stunden aus dem Netz.',
                style: textTheme.bodyMedium,
              ),
              if (widget.onEditValue != null) ...[
                const SizedBox(height: 16),
                OutlinedButton(
                  onPressed: widget.onEditValue,
                  child: const Text('Nur den Gesamtwert eintragen'),
                ),
              ],
            ] else ...[
              AmountHeadline(
                label: 'Wert heute',
                amount: formatEuro(_int(data['total_cents']) / 100),
                note: gain is int && cost is int
                    ? '${formatSignedEuro(gain / 100)} gegenüber Einstand '
                          '${formatEuro(cost / 100)}'
                    : null,
                size: 40,
              ),
              const SizedBox(height: 20),
              for (final item in items)
                _HoldingRow(
                  item: item,
                  onTap: item['source'] == 'hand' && controller.canEditHoldings
                      ? () => _edit(item)
                      : null,
                ),
              const SizedBox(height: 10),
              if (pricesAt is String && pricesAt.length >= 16)
                Text(
                  'Kurse zuletzt geholt: ${formatShortDate(pricesAt.substring(0, 10))}, '
                  '${pricesAt.substring(11, 16)} Uhr',
                  style: textTheme.bodySmall,
                ),
              if (data['from_bank'] == true)
                Text(
                  'Positionen von der Bank kommen mit jedem Bankabruf neu.',
                  style: textTheme.bodySmall,
                ),
              if (manual && controller.canEditHoldings) ...[
                const SizedBox(height: 12),
                OutlinedButton.icon(
                  onPressed: _fetching ? null : _fetchPrices,
                  icon: const Icon(Icons.refresh_rounded),
                  label: Text(
                    _fetching ? 'Einen Moment …' : 'Kurse jetzt holen',
                  ),
                ),
              ],
              if (_error != null) ...[
                const SizedBox(height: 8),
                Text(
                  _error!,
                  style: textTheme.bodySmall?.copyWith(color: klar.warn),
                ),
              ],
            ],
          ],
        ),
      ),
    );
  }
}

class _HoldingRow extends StatelessWidget {
  const _HoldingRow({required this.item, this.onTap});

  final Map<String, dynamic> item;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    final quantity = _double(item['quantity']) ?? 0;
    final price = _double(item['price']);
    final value = item['value_cents'];
    final gain = item['gain_cents'];
    final error = item['error'];
    final crypto = item['kind'] == 'krypto';
    final detail = [
      crypto ? formatQuantity(quantity) : '${formatQuantity(quantity)} Stück',
      if (price != null) 'je ${formatPrice(price)}',
      if (item['source'] == 'bank') 'von der Bank',
      if (item['source'] == 'datei') 'aus dem Export',
    ].join(' · ');
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(14),
        child: OutlinedPanel(
          child: Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      item['name']?.toString() ?? 'Position',
                      style: textTheme.titleMedium,
                    ),
                    const SizedBox(height: 2),
                    Text(detail, style: textTheme.bodySmall),
                    if (error is String && error.isNotEmpty)
                      Text(
                        error,
                        style: textTheme.bodySmall?.copyWith(color: klar.warn),
                      ),
                  ],
                ),
              ),
              const SizedBox(width: 10),
              Column(
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  Text(
                    value is int ? formatEuro(value / 100) : '–',
                    style: textTheme.titleMedium,
                  ),
                  if (gain is int)
                    Text(
                      formatSignedEuro(gain / 100),
                      style: textTheme.bodySmall?.copyWith(
                        color: gain < 0 ? klar.warn : null,
                      ),
                    ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// Neue Position (ohne [item]) oder Stückzahl und Einstand einer bestehenden.
class HoldingSheet extends StatefulWidget {
  const HoldingSheet({
    required this.controller,
    required this.accountId,
    this.item,
    super.key,
  });

  final MobileConnectionController controller;
  final int accountId;
  final Map<String, dynamic>? item;

  @override
  State<HoldingSheet> createState() => _HoldingSheetState();
}

class _HoldingSheetState extends State<HoldingSheet> {
  final _query = TextEditingController();
  late final TextEditingController _quantity;
  late final TextEditingController _cost;
  String _kind = 'wertpapier';
  List<Map<String, dynamic>> _hits = const [];
  Map<String, dynamic>? _picked;
  bool _searching = false;
  bool _saving = false;
  String? _error;

  bool get _isNew => widget.item == null;

  @override
  void initState() {
    super.initState();
    final item = widget.item;
    final quantity = _double(item?['quantity']);
    final cost = item?['cost_cents'];
    _quantity = TextEditingController(
      text: quantity == null
          ? ''
          : formatQuantity(quantity).replaceAll('.', ''),
    );
    _cost = TextEditingController(
      text: cost is int && cost > 0
          ? (cost / 100).toStringAsFixed(2).replaceAll('.', ',')
          : '',
    );
  }

  @override
  void dispose() {
    _query.dispose();
    _quantity.dispose();
    _cost.dispose();
    super.dispose();
  }

  Future<void> _search() async {
    final query = _query.text.trim();
    if (query.length < 2) {
      setState(() => _error = 'Bitte mindestens zwei Zeichen eingeben.');
      return;
    }
    setState(() {
      _searching = true;
      _error = null;
      _picked = null;
    });
    final result = await widget.controller.readOnce(
      (api) => api.searchHoldings(query, _kind),
    );
    if (!mounted) return;
    final items = result.data?['items'];
    setState(() {
      _searching = false;
      _error = result.error;
      _hits = items is List
          ? items.whereType<Map>().map(Map<String, dynamic>.from).toList()
          : const [];
      if (result.error == null && _hits.isEmpty) _error = 'Nichts gefunden.';
    });
  }

  Future<void> _save() async {
    final quantity = parseQuantity(_quantity.text);
    if (quantity == null) {
      setState(() => _error = 'Bitte eine Stückzahl größer als 0 eingeben.');
      return;
    }
    final costText = _cost.text.trim();
    final cost = costText.isEmpty ? null : parseAmountToCents(costText);
    if (costText.isNotEmpty && cost == null) {
      setState(() => _error = 'Der Einstand ist kein gültiger Betrag.');
      return;
    }
    final picked = _picked;
    if (_isNew && picked == null) {
      setState(() => _error = 'Bitte erst suchen und einen Treffer wählen.');
      return;
    }
    setState(() {
      _saving = true;
      _error = null;
    });
    final navigator = Navigator.of(context);
    final error = _isNew
        ? await widget.controller.addHolding(widget.accountId, {
            'kind': _kind,
            'symbol': picked!['symbol'],
            if (picked['isin'] is String) 'isin': picked['isin'],
            'name': picked['name'],
            'quantity': quantity,
            'cost_cents': cost?.abs(),
          })
        : await widget.controller.updateHolding(_int(widget.item!['id']), {
            'quantity': quantity,
            'cost_cents': cost?.abs(),
          });
    if (!mounted) return;
    if (error != null) {
      setState(() {
        _saving = false;
        _error = error;
      });
      return;
    }
    navigator.pop(true);
  }

  Future<void> _delete() async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Position löschen?'),
        content: Text(widget.item?['name']?.toString() ?? ''),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: const Text('Abbrechen'),
          ),
          TextButton(
            onPressed: () => Navigator.of(context).pop(true),
            child: const Text('Löschen'),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;
    setState(() => _saving = true);
    final navigator = Navigator.of(context);
    final error = await widget.controller.deleteHolding(
      _int(widget.item!['id']),
    );
    if (!mounted) return;
    if (error != null) {
      setState(() {
        _saving = false;
        _error = error;
      });
      return;
    }
    navigator.pop(true);
  }

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final klar = KlarColors.of(context);
    final picked = _picked;
    return SafeArea(
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(
              _isNew
                  ? 'Position hinzufügen'
                  : widget.item?['name']?.toString() ?? 'Position',
              style: textTheme.titleLarge,
            ),
            const SizedBox(height: 14),
            if (_isNew) ...[
              SegmentedButton<String>(
                segments: const [
                  ButtonSegment(
                    value: 'wertpapier',
                    label: Text('Aktie, ETF, Fonds'),
                  ),
                  ButtonSegment(value: 'krypto', label: Text('Krypto')),
                ],
                selected: {_kind},
                onSelectionChanged: _saving
                    ? null
                    : (value) => setState(() {
                        _kind = value.first;
                        _hits = const [];
                        _picked = null;
                      }),
              ),
              const SizedBox(height: 12),
              TextField(
                controller: _query,
                enabled: !_saving,
                autofocus: true,
                textInputAction: TextInputAction.search,
                decoration: InputDecoration(
                  labelText: _kind == 'krypto'
                      ? 'Name oder Kürzel, etwa Bitcoin'
                      : 'ISIN, WKN oder Name',
                  suffixIcon: IconButton(
                    tooltip: 'Suchen',
                    onPressed: _searching ? null : _search,
                    icon: const Icon(Icons.search_rounded),
                  ),
                ),
                onSubmitted: (_) => _search(),
              ),
              if (_searching)
                const Padding(
                  padding: EdgeInsets.all(12),
                  child: Center(child: CircularProgressIndicator()),
                ),
              if (picked != null)
                Padding(
                  padding: const EdgeInsets.only(top: 10),
                  child: Text(
                    'Gewählt: ${picked['name']} (${picked['code']}'
                    '${picked['exchange'] is String ? ', ${picked['exchange']}' : ''})',
                    style: textTheme.bodyMedium,
                  ),
                )
              else
                for (final hit in _hits)
                  ListTile(
                    contentPadding: EdgeInsets.zero,
                    title: Text(hit['name']?.toString() ?? ''),
                    subtitle: Text(
                      [
                        hit['code']?.toString() ?? '',
                        if (hit['exchange'] is String) hit['exchange'],
                      ].join(' · '),
                    ),
                    onTap: () => setState(() {
                      _picked = hit;
                      _error = null;
                    }),
                  ),
              const SizedBox(height: 12),
            ],
            TextField(
              controller: _quantity,
              enabled: !_saving,
              keyboardType: const TextInputType.numberWithOptions(
                decimal: true,
              ),
              decoration: const InputDecoration(labelText: 'Stückzahl'),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: _cost,
              enabled: !_saving,
              keyboardType: const TextInputType.numberWithOptions(
                decimal: true,
              ),
              decoration: const InputDecoration(
                labelText: 'Einstand gesamt (optional)',
                suffixText: '€',
              ),
            ),
            const SizedBox(height: 6),
            Text(
              'Mit dem Einstand zeigt Kassensturz Gewinn oder Verlust.',
              style: textTheme.bodySmall,
            ),
            if (_error != null) ...[
              const SizedBox(height: 10),
              Text(_error!, style: TextStyle(color: klar.warn, fontSize: 13)),
            ],
            const SizedBox(height: 16),
            FilledButton(
              onPressed: _saving ? null : _save,
              child: Text(
                _saving
                    ? 'Einen Moment …'
                    : _isNew
                    ? 'Hinzufügen'
                    : 'Speichern',
              ),
            ),
            if (!_isNew) ...[
              const SizedBox(height: 8),
              TextButton(
                onPressed: _saving ? null : _delete,
                child: const Text('Position löschen'),
              ),
            ],
          ],
        ),
      ),
    );
  }
}
