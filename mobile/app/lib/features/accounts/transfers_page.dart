import 'package:material_ui/material_ui.dart';

import '../../core/formatting.dart';
import '../../core/networking/mobile_api_client.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/networking/mobile_models.dart';
import '../../core/widgets/klar_widgets.dart';

/// Öffnet die regelmäßigen Umbuchungen.
Future<void> showTransfersPage(
  BuildContext context, {
  required MobileConnectionController controller,
}) => Navigator.of(context).push(
  MaterialPageRoute<void>(
    builder: (_) => TransfersPage(controller: controller),
  ),
);

int _int(Object? value) => value is int ? value : 0;

List<Map<String, dynamic>> _maps(Object? value) => value is List
    ? value.whereType<Map>().map(Map<String, dynamic>.from).toList()
    : const [];

const transferIntervals = {
  1: 'monatlich',
  3: 'vierteljährlich',
  6: 'halbjährlich',
  12: 'jährlich',
};

/// Was eine erkannte Umbuchung gerade für die Prognose bedeutet.
String transferStateLabel(String? state) => switch (state) {
  'counted' => 'zählt',
  'confirmed' => 'bestätigt',
  'excluded' => 'ausgeschlossen',
  'replaced' => 'ersetzt durch eine eigene',
  _ => state ?? '',
};

/// Regelmäßige Umbuchungen zwischen eigenen Konten: eigene anlegen, erkannte
/// bestätigen oder ausschließen.
class TransfersPage extends StatefulWidget {
  const TransfersPage({required this.controller, super.key});

  final MobileConnectionController controller;

  @override
  State<TransfersPage> createState() => _TransfersPageState();
}

class _TransfersPageState extends State<TransfersPage> {
  Map<String, dynamic>? _data;
  String? _error;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final result = await widget.controller.readOnce((api) => api.transfers());
    if (!mounted) return;
    setState(() {
      _data = result.data;
      _error = result.error;
    });
  }

  Future<void> _run(
    Future<Map<String, dynamic>> Function(MobileApiClient api) call,
    String done,
  ) async {
    setState(() => _busy = true);
    final messenger = ScaffoldMessenger.of(context);
    final error = await widget.controller.changeTransfer((api) => call(api));
    if (!mounted) return;
    setState(() => _busy = false);
    messenger.showSnackBar(SnackBar(content: Text(error ?? done)));
    await _load();
  }

  Future<void> _add() async {
    final body = await showModalBottomSheet<Map<String, dynamic>>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (context) => Padding(
        padding: EdgeInsets.only(
          bottom: MediaQuery.viewInsetsOf(context).bottom,
        ),
        child: TransferForm(accounts: _accounts()),
      ),
    );
    if (body == null) return;
    await _run((api) => api.createTransfer(body), 'Umbuchung angelegt.');
  }

  List<({int id, String name})> _accounts() {
    final accounts = widget.controller.overviewData?['accounts'];
    return [
      if (accounts is List)
        for (final a in accounts.whereType<Map>())
          if (a['id'] is int)
            (id: a['id'] as int, name: a['name']?.toString() ?? ''),
    ];
  }

  @override
  Widget build(BuildContext context) {
    final data = _data;
    final textTheme = Theme.of(context).textTheme;
    final canEdit = widget.controller.canManageTransfers && !_busy;
    final rules = _maps(data?['rules']);
    final detected = _maps(data?['detected']);
    return Scaffold(
      appBar: AppBar(title: const Text('Umbuchungen')),
      floatingActionButton: widget.controller.canManageTransfers
          ? FloatingActionButton.extended(
              onPressed: _busy ? null : _add,
              icon: const Icon(Icons.add_rounded),
              label: const Text('Umbuchung'),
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
            else ...[
              Text(data['text']?.toString() ?? '', style: textTheme.bodySmall),
              const SizedBox(height: 16),
              Text('Eigene', style: textTheme.titleMedium),
              const SizedBox(height: 6),
              if (rules.isEmpty)
                Text('Noch keine.', style: textTheme.bodySmall),
              for (final r in rules)
                _Row(
                  title: '${r['source']} → ${r['target']}',
                  subtitle:
                      '${transferIntervals[r['months']] ?? 'monatlich'} am '
                      '${r['day']}.'
                      '${r['end_on'] is String ? ', bis ${formatShortDate(r['end_on'] as String)}' : ''}',
                  amount: formatEuro(_int(r['cents']) / 100),
                  actions: [
                    if (canEdit)
                      (
                        'Entfernen',
                        () => _run(
                          (api) => api.deleteTransfer(_int(r['id'])),
                          'Entfernt.',
                        ),
                      ),
                  ],
                ),
              const SizedBox(height: 16),
              Text('Erkannt', style: textTheme.titleMedium),
              const SizedBox(height: 6),
              if (detected.isEmpty)
                Text(
                  'Kassensturz hat keine regelmäßige Umbuchung erkannt.',
                  style: textTheme.bodySmall,
                ),
              for (final d in detected)
                _Row(
                  title: '${d['source']} → ${d['target']}',
                  subtitle:
                      'um den ${d['day']}., '
                      '${transferStateLabel(d['state']?.toString())}',
                  amount: formatEuro(_int(d['cents']) / 100),
                  actions: [
                    if (canEdit && d['state'] == 'counted') ...[
                      (
                        'Bestätigen',
                        () => _run(
                          (api) => api.createTransfer({
                            'source_id': d['source_id'],
                            'target_id': d['target_id'],
                            'cents': d['cents'],
                            'day': d['day'],
                            'detected_key': d['key'],
                          }),
                          'Bestätigt.',
                        ),
                      ),
                      (
                        'Ausschließen',
                        () => _run(
                          (api) => api.excludeTransfer(d['key'].toString()),
                          'Zählt nicht mehr.',
                        ),
                      ),
                    ],
                    if (canEdit &&
                        (d['state'] == 'excluded' ||
                            d['state'] == 'confirmed') &&
                        d['rule_id'] is int)
                      (
                        d['state'] == 'excluded'
                            ? 'Wieder zählen'
                            : 'Bestätigung lösen',
                        () => _run(
                          (api) => api.deleteTransfer(d['rule_id'] as int),
                          'Erledigt.',
                        ),
                      ),
                  ],
                ),
            ],
          ],
        ),
      ),
    );
  }
}

class _Row extends StatelessWidget {
  const _Row({
    required this.title,
    required this.subtitle,
    required this.amount,
    required this.actions,
  });

  final String title;
  final String subtitle;
  final String amount;
  final List<(String, VoidCallback)> actions;

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: OutlinedPanel(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Expanded(child: Text(title, style: textTheme.titleMedium)),
                Text(amount, style: textTheme.titleMedium),
              ],
            ),
            const SizedBox(height: 3),
            Text(subtitle, style: textTheme.bodySmall),
            if (actions.isNotEmpty)
              Wrap(
                spacing: 4,
                children: [
                  for (final (label, onTap) in actions)
                    TextButton(onPressed: onTap, child: Text(label)),
                ],
              ),
          ],
        ),
      ),
    );
  }
}

/// Formular für eine neue Umbuchung; gibt den Anfragekörper zurück.
class TransferForm extends StatefulWidget {
  const TransferForm({required this.accounts, super.key});

  final List<({int id, String name})> accounts;

  @override
  State<TransferForm> createState() => _TransferFormState();
}

class _TransferFormState extends State<TransferForm> {
  late int? _source = widget.accounts.isEmpty ? null : widget.accounts[0].id;
  late int? _target = widget.accounts.length < 2 ? null : widget.accounts[1].id;
  final _amount = TextEditingController();
  final _day = TextEditingController(text: '1');
  int _months = 1;
  String? _error;

  @override
  void dispose() {
    _amount.dispose();
    _day.dispose();
    super.dispose();
  }

  void _save() {
    final cents = parseAmountToCents(_amount.text.trim());
    final day = int.tryParse(_day.text.trim());
    if (_source == null || _target == null || _source == _target) {
      setState(() => _error = 'Bitte zwei verschiedene Konten wählen.');
      return;
    }
    if (cents == null) {
      setState(() => _error = 'Bitte gib den Betrag ein.');
      return;
    }
    if (day == null || day < 1 || day > 31) {
      setState(() => _error = 'Der Tag muss zwischen 1 und 31 liegen.');
      return;
    }
    Navigator.of(context).pop({
      'source_id': _source,
      'target_id': _target,
      'cents': cents,
      'day': day,
      'months': _months,
    });
  }

  @override
  Widget build(BuildContext context) {
    final items = [
      for (final a in widget.accounts)
        DropdownMenuItem(value: a.id, child: Text(a.name)),
    ];
    return SafeArea(
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(
              'Neue Umbuchung',
              style: Theme.of(context).textTheme.titleLarge,
            ),
            const SizedBox(height: 12),
            DropdownButtonFormField<int>(
              initialValue: _source,
              decoration: const InputDecoration(labelText: 'Von'),
              items: items,
              onChanged: (v) => setState(() => _source = v),
            ),
            const SizedBox(height: 12),
            DropdownButtonFormField<int>(
              initialValue: _target,
              decoration: const InputDecoration(labelText: 'An'),
              items: items,
              onChanged: (v) => setState(() => _target = v),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: _amount,
              keyboardType: const TextInputType.numberWithOptions(
                decimal: true,
              ),
              decoration: const InputDecoration(
                labelText: 'Betrag',
                suffixText: '€',
              ),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: _day,
              keyboardType: TextInputType.number,
              decoration: const InputDecoration(labelText: 'Am Tag'),
            ),
            const SizedBox(height: 12),
            DropdownButtonFormField<int>(
              initialValue: _months,
              decoration: const InputDecoration(labelText: 'Rhythmus'),
              items: [
                for (final e in transferIntervals.entries)
                  DropdownMenuItem(value: e.key, child: Text(e.value)),
              ],
              onChanged: (v) => setState(() => _months = v ?? 1),
            ),
            if (_error != null) ...[
              const SizedBox(height: 10),
              Text(_error!, style: const TextStyle(fontSize: 13)),
            ],
            const SizedBox(height: 16),
            SizedBox(
              width: double.infinity,
              child: FilledButton(
                onPressed: _save,
                child: const Text('Anlegen'),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
