import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/formatting.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/widgets/klar_widgets.dart';
import '../../core/networking/mobile_models.dart';

const _path = '/api/v1/exemption';

List<Map<String, dynamic>> _maps(Object? raw) => [
  if (raw is List)
    for (final entry in raw.whereType<Map>()) Map<String, dynamic>.from(entry),
];

/// Freistellungsaufträge je Bank: was verteilt und was davon verbraucht ist.
class ExemptionPage extends StatefulWidget {
  const ExemptionPage({required this.controller, super.key});

  final MobileConnectionController controller;

  @override
  State<ExemptionPage> createState() => _ExemptionPageState();
}

class _ExemptionPageState extends State<ExemptionPage> {
  Map<String, dynamic>? _data;
  String? _error;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load({int? year}) async {
    final result = await widget.controller.request(
      'GET',
      _path,
      query: year == null ? null : {'year': '$year'},
    );
    if (!mounted) return;
    setState(() {
      _error = result.error;
      _data = result.data ?? _data;
    });
  }

  Future<void> _setJoint(bool joint) async {
    setState(() => _busy = true);
    final result = await widget.controller.request(
      'PUT',
      '$_path/joint',
      body: {'joint': joint},
    );
    if (!mounted) return;
    if (result.error == null) await _load(year: _data?['year'] as int?);
    if (!mounted) return;
    setState(() {
      _busy = false;
      _error = result.error ?? _error;
    });
  }

  Future<void> _edit([Map<String, dynamic>? order]) async {
    final saved = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (context) => Padding(
        padding: EdgeInsets.only(
          bottom: MediaQuery.viewInsetsOf(context).bottom,
        ),
        child: _OrderSheet(
          controller: widget.controller,
          data: _data!,
          order: order,
        ),
      ),
    );
    if (saved == true && mounted) await _load(year: _data?['year'] as int?);
  }

  static String _euro(Object? cents) => formatEuro((cents as int? ?? 0) / 100);

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    final data = _data;
    final free = data?['free_cents'] as int? ?? 0;
    final limit = data?['limit_cents'] as int? ?? 0;
    return Scaffold(
      appBar: AppBar(title: const Text('Freistellungsaufträge')),
      body: SafeArea(
        child: data == null
            ? Center(
                child: _error == null
                    ? const CircularProgressIndicator()
                    : Padding(
                        padding: const EdgeInsets.all(24),
                        child: Text(_error!, textAlign: TextAlign.center),
                      ),
              )
            : RefreshIndicator(
                onRefresh: () => _load(year: data['year'] as int?),
                child: ListView(
                  physics: const AlwaysScrollableScrollPhysics(),
                  padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
                  children: [
                    Wrap(
                      spacing: 8,
                      children: [
                        for (final year
                            in (data['years'] as List).whereType<int>())
                          ChoiceChip(
                            label: Text('$year'),
                            selected: year == data['year'],
                            onSelected: (_) => _load(year: year),
                          ),
                      ],
                    ),
                    const SizedBox(height: 12),
                    Text(
                      '${_euro(data['assigned_cents'])} von ${_euro(limit)} verteilt',
                      style: textTheme.headlineSmall,
                    ),
                    const SizedBox(height: 4),
                    Text(
                      free < 0
                          ? 'Das sind ${_euro(-free)} mehr als der Sparer-Pauschbetrag. '
                                'Verringere einen Auftrag bei deiner Bank.'
                          : '${_euro(free)} noch frei',
                      style: textTheme.bodyMedium?.copyWith(
                        color: free < 0 ? klar.warn : null,
                      ),
                    ),
                    const SizedBox(height: 4),
                    Text(
                      'Gebuchte Zinsen und Dividenden ${data['year']}: '
                      '${_euro(data['income_cents'])}',
                      style: textTheme.bodyMedium,
                    ),
                    const SizedBox(height: 18),
                    for (final order in _maps(data['orders'])) ...[
                      LinkTile(
                        icon: Icons.account_balance_outlined,
                        title: '${order['bank']}, ${_euro(order['cents'])}',
                        subtitle: [
                          '${_euro(order['used_cents'])} verbraucht'
                              '${(order['over_cents'] as int? ?? 0) > 0 ? ', ${_euro(order['over_cents'])} darüber' : ''}',
                          if ((order['accounts'] as List).isEmpty)
                            'Kein Konto verknüpft'
                          else
                            (order['accounts'] as List).join(', '),
                        ].join('\n'),
                        onTap: () => _edit(order),
                      ),
                      const SizedBox(height: 10),
                    ],
                    for (final account in _maps(data['uncovered']))
                      Padding(
                        padding: const EdgeInsets.symmetric(vertical: 6),
                        child: Text(
                          '${account['name']}: ${_euro(account['income_cents'])} '
                          'ohne eingetragenen Auftrag',
                          style: textTheme.bodyMedium?.copyWith(
                            color: klar.warn,
                          ),
                        ),
                      ),
                    const SizedBox(height: 8),
                    FilledButton(
                      onPressed: _busy ? null : _edit,
                      child: const Text('Auftrag eintragen'),
                    ),
                    SwitchListTile(
                      contentPadding: EdgeInsets.zero,
                      title: const Text('Zusammen veranlagt'),
                      subtitle: const Text('2.000 € statt 1.000 €'),
                      value: data['joint'] == true,
                      onChanged: _busy ? null : _setJoint,
                    ),
                    if (_error != null)
                      Text(_error!, style: TextStyle(color: klar.warn)),
                    const SizedBox(height: 8),
                    Text(
                      'Gezählt wird, was auf deinen Konten gebucht ist. '
                      'Kursgewinne und die Vorabpauschale fehlen, und wo die '
                      'Bank schon Steuer abgezogen hat, steht nur der Rest. '
                      'Genau ist die Angabe deiner Bank.',
                      style: textTheme.bodySmall,
                    ),
                  ],
                ),
              ),
      ),
    );
  }
}

class _OrderSheet extends StatefulWidget {
  const _OrderSheet({required this.controller, required this.data, this.order});

  final MobileConnectionController controller;
  final Map<String, dynamic> data;
  final Map<String, dynamic>? order;

  @override
  State<_OrderSheet> createState() => _OrderSheetState();
}

class _OrderSheetState extends State<_OrderSheet> {
  late final _bank = TextEditingController(
    text: widget.order?['bank'] as String? ?? '',
  );
  late final _amount = TextEditingController(
    text: switch (widget.order?['cents']) {
      final int cents => (cents / 100).toStringAsFixed(2).replaceAll('.', ','),
      _ => '',
    },
  );
  late final Set<int> _picked = {...?_ids(widget.order)};
  bool _busy = false;
  bool _confirmDelete = false;
  String? _error;

  static List<int>? _ids(Map<String, dynamic>? order) =>
      (order?['account_ids'] as List?)?.whereType<int>().toList();

  @override
  void dispose() {
    _bank.dispose();
    _amount.dispose();
    super.dispose();
  }

  Future<void> _send(String method, [Map<String, dynamic>? body]) async {
    final id = widget.order?['id'];
    setState(() {
      _busy = true;
      _error = null;
    });
    final result = await widget.controller.request(
      method,
      id == null ? '$_path/orders' : '$_path/orders/$id',
      body: body,
    );
    if (!mounted) return;
    if (result.error == null) {
      Navigator.of(context).pop(true);
      return;
    }
    setState(() {
      _busy = false;
      _error = result.error;
    });
  }

  void _save() {
    final bank = _bank.text.trim();
    final cents = parseAmountToCents(_amount.text.trim());
    if (bank.isEmpty || cents == null || cents <= 0) {
      setState(
        () => _error = bank.isEmpty
            ? 'Bitte gib den Namen der Bank ein.'
            : 'Bitte gib einen Betrag ein.',
      );
      return;
    }
    _send(widget.order == null ? 'POST' : 'PUT', {
      'bank': bank,
      'cents': cents,
      'account_ids': _picked.toList(),
    });
  }

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final taken = {
      for (final order in _maps(widget.data['orders']))
        if (order['id'] != widget.order?['id']) ...?_ids(order),
    };
    return SafeArea(
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text('Freistellungsauftrag', style: textTheme.titleLarge),
            const SizedBox(height: 4),
            Text(
              'Trag ein, was du bei der Bank erteilt hast. Kassensturz schickt '
              'nichts an die Bank.',
              style: textTheme.bodySmall,
            ),
            const SizedBox(height: 12),
            TextField(
              controller: _bank,
              enabled: !_busy,
              maxLength: 60,
              decoration: const InputDecoration(labelText: 'Bank'),
            ),
            TextField(
              controller: _amount,
              enabled: !_busy,
              keyboardType: const TextInputType.numberWithOptions(
                decimal: true,
              ),
              decoration: const InputDecoration(
                labelText: 'Betrag',
                suffixText: '€',
              ),
            ),
            const SizedBox(height: 12),
            Text('Konten bei dieser Bank', style: textTheme.titleSmall),
            for (final account in _maps(widget.data['accounts']))
              if (!taken.contains(account['id']))
                CheckboxListTile(
                  contentPadding: EdgeInsets.zero,
                  title: Text('${account['name']}'),
                  value: _picked.contains(account['id']),
                  onChanged: _busy
                      ? null
                      : (value) => setState(() {
                          final id = account['id'] as int;
                          value == true ? _picked.add(id) : _picked.remove(id);
                        }),
                ),
            if (_error != null)
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 8),
                child: Text(
                  _error!,
                  style: TextStyle(color: KlarColors.of(context).warn),
                ),
              ),
            const SizedBox(height: 8),
            FilledButton(
              onPressed: _busy ? null : _save,
              child: const Text('Speichern'),
            ),
            if (widget.order != null)
              TextButton(
                onPressed: _busy
                    ? null
                    : () => _confirmDelete
                          ? _send('DELETE')
                          : setState(() => _confirmDelete = true),
                child: Text(
                  _confirmDelete ? 'Wirklich entfernen?' : 'Entfernen',
                ),
              ),
          ],
        ),
      ),
    );
  }
}
