import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/formatting.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/networking/mobile_models.dart';
import '../../core/widgets/klar_widgets.dart';

const _path = '/api/v1/wishes';
const _waits = [1, 3, 7, 14, 30];

List<Map<String, dynamic>> _maps(Object? raw) => [
  if (raw is List)
    for (final entry in raw.whereType<Map>()) Map<String, dynamic>.from(entry),
];

String _euro(Object? cents) => formatEuro((cents as int? ?? 0) / 100);

String _days(int days) => days == 1 ? '1 Tag' : '$days Tage';

String? _budgetText(Map<String, dynamic> wish) {
  final budget = wish['budget'];
  if (budget is! Map) return null;
  final left = budget['left_cents'] as int? ?? 0;
  return left > 0
      ? 'Im Budget ${budget['name']} sind noch ${_euro(left)} übrig.'
      : 'Das Budget ${budget['name']} ist aufgebraucht.';
}

/// Wunschliste mit Bedenkzeit: aufschreiben, warten, dann entscheiden.
class WishesPage extends StatefulWidget {
  const WishesPage({required this.controller, super.key});

  final MobileConnectionController controller;

  @override
  State<WishesPage> createState() => _WishesPageState();
}

class _WishesPageState extends State<WishesPage> {
  Map<String, dynamic>? _data;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final result = await widget.controller.request('GET', _path);
    if (!mounted) return;
    setState(() {
      _error = result.error;
      _data = result.data ?? _data;
    });
  }

  /// Öffnet ein Blatt; es gibt nach dem Speichern die neue Liste zurück.
  Future<void> _open(Widget sheet) async {
    final data = await showModalBottomSheet<Map<String, dynamic>>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (context) => Padding(
        padding: EdgeInsets.only(
          bottom: MediaQuery.viewInsetsOf(context).bottom,
        ),
        child: sheet,
      ),
    );
    if (data == null || !mounted) return;
    setState(() {
      _data = data;
      _error = null;
    });
  }

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    final data = _data;
    final open = _maps(data?['open']);
    final closed = _maps(data?['closed']);
    final saved = data?['saved_cents'] as int? ?? 0;
    return Scaffold(
      appBar: AppBar(title: const Text('Wunschliste')),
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
                onRefresh: _load,
                child: ListView(
                  physics: const AlwaysScrollableScrollPhysics(),
                  padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
                  children: [
                    if (saved > 0) ...[
                      Text(
                        '${_euro(saved)} nicht ausgegeben',
                        style: textTheme.headlineSmall,
                      ),
                      const SizedBox(height: 4),
                    ],
                    Text(
                      'Schreib auf, was du haben willst, statt es gleich zu '
                      'kaufen. Nach der Bedenkzeit fragt Kassensturz, ob du es '
                      'noch willst.',
                      style: textTheme.bodyMedium,
                    ),
                    const SizedBox(height: 16),
                    FilledButton(
                      onPressed: () => _open(
                        _NewWishSheet(
                          controller: widget.controller,
                          waitDays: data['wait_days'] as int? ?? 7,
                        ),
                      ),
                      child: const Text('Wunsch aufschreiben'),
                    ),
                    if (_error != null) ...[
                      const SizedBox(height: 8),
                      Text(_error!, style: TextStyle(color: klar.warn)),
                    ],
                    const SizedBox(height: 18),
                    if (open.isEmpty)
                      const QuietMessage('Gerade steht nichts auf der Liste.'),
                    for (final wish in open) ...[
                      LinkTile(
                        icon: wish['due'] == true
                            ? Icons.notifications_active_outlined
                            : Icons.hourglass_empty_rounded,
                        title: '${wish['name']}, ${_euro(wish['cents'])}',
                        subtitle: [
                          if (wish['due'] == true)
                            'Bedenkzeit ist um. Willst du es noch?'
                          else
                            'Noch ${_days(wish['days_left'] as int? ?? 0)} '
                                'Bedenkzeit',
                          ?_budgetText(wish),
                        ].join('\n'),
                        onTap: () => _open(
                          _WishSheet(controller: widget.controller, wish: wish),
                        ),
                      ),
                      const SizedBox(height: 10),
                    ],
                    if (closed.isNotEmpty) ...[
                      const SizedBox(height: 12),
                      const SectionTitle('Zuletzt entschieden'),
                      const SizedBox(height: 8),
                      for (final wish in closed) ...[
                        LinkTile(
                          icon: wish['status'] == 'bought'
                              ? Icons.shopping_bag_outlined
                              : Icons.savings_outlined,
                          title: '${wish['name']}, ${_euro(wish['cents'])}',
                          subtitle: _closedText(wish),
                          onTap: () => _open(
                            _WishSheet(
                              controller: widget.controller,
                              wish: wish,
                            ),
                          ),
                        ),
                        const SizedBox(height: 10),
                      ],
                    ],
                  ],
                ),
              ),
      ),
    );
  }
}

String _closedText(Map<String, dynamic> wish) =>
    '${wish['status'] == 'bought' ? 'Gekauft' : 'Nicht gekauft'} am '
    '${formatShortDate(wish['decided_on']?.toString() ?? '')}';

class _WaitPicker extends StatelessWidget {
  const _WaitPicker({
    required this.label,
    required this.days,
    required this.onChanged,
  });

  final String label;
  final int days;
  final ValueChanged<int>? onChanged;

  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      Text(label, style: Theme.of(context).textTheme.titleSmall),
      const SizedBox(height: 6),
      Wrap(
        spacing: 8,
        children: [
          for (final option in {..._waits, days}.toList()..sort())
            ChoiceChip(
              label: Text(_days(option)),
              selected: option == days,
              onSelected: onChanged == null ? null : (_) => onChanged!(option),
            ),
        ],
      ),
    ],
  );
}

class _NewWishSheet extends StatefulWidget {
  const _NewWishSheet({required this.controller, required this.waitDays});

  final MobileConnectionController controller;
  final int waitDays;

  @override
  State<_NewWishSheet> createState() => _NewWishSheetState();
}

class _NewWishSheetState extends State<_NewWishSheet> {
  final _name = TextEditingController();
  final _amount = TextEditingController();
  late int _wait = widget.waitDays;
  int? _categoryId;
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    _name.dispose();
    _amount.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    final name = _name.text.trim();
    final cents = parseAmountToCents(_amount.text.trim());
    if (name.isEmpty || cents == null || cents <= 0) {
      setState(
        () => _error = name.isEmpty
            ? 'Bitte schreib auf, was du kaufen möchtest.'
            : 'Bitte gib einen Betrag ein.',
      );
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    final result = await widget.controller.request(
      'POST',
      _path,
      body: {
        'name': name,
        'cents': cents,
        'days': _wait,
        'category_id': ?_categoryId,
      },
    );
    if (!mounted) return;
    if (result.error == null) {
      Navigator.of(context).pop(result.data);
      return;
    }
    setState(() {
      _busy = false;
      _error = result.error;
    });
  }

  @override
  Widget build(BuildContext context) {
    final categories =
        widget.controller.categories
            .where((category) => category.kind == 'expense')
            .toList()
          ..sort((a, b) => a.name.compareTo(b.name));
    return SafeArea(
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(
              'Wunsch aufschreiben',
              style: Theme.of(context).textTheme.titleLarge,
            ),
            const SizedBox(height: 12),
            TextField(
              key: const ValueKey('wish-name'),
              controller: _name,
              autofocus: true,
              enabled: !_busy,
              maxLength: 80,
              decoration: const InputDecoration(
                labelText: 'Was möchtest du kaufen?',
                counterText: '',
              ),
            ),
            const SizedBox(height: 12),
            TextField(
              key: const ValueKey('wish-amount'),
              controller: _amount,
              enabled: !_busy,
              keyboardType: const TextInputType.numberWithOptions(
                decimal: true,
              ),
              decoration: const InputDecoration(
                labelText: 'Preis',
                suffixText: '€',
              ),
            ),
            const SizedBox(height: 12),
            DropdownButtonFormField<int?>(
              initialValue: _categoryId,
              isExpanded: true,
              decoration: const InputDecoration(
                labelText: 'Kategorie (optional)',
              ),
              items: [
                const DropdownMenuItem(child: Text('Keine')),
                for (final category in categories)
                  DropdownMenuItem(
                    value: category.id,
                    child: Text(category.name),
                  ),
              ],
              onChanged: _busy
                  ? null
                  : (value) => setState(() => _categoryId = value),
            ),
            const SizedBox(height: 16),
            _WaitPicker(
              label: 'Bedenkzeit',
              days: _wait,
              onChanged: _busy ? null : (days) => setState(() => _wait = days),
            ),
            if (_error != null) ...[
              const SizedBox(height: 10),
              Text(
                _error!,
                style: TextStyle(color: KlarColors.of(context).warn),
              ),
            ],
            const SizedBox(height: 16),
            FilledButton(
              onPressed: _busy ? null : _save,
              child: Text(_busy ? 'Speichert …' : 'Aufschreiben'),
            ),
          ],
        ),
      ),
    );
  }
}

class _WishSheet extends StatefulWidget {
  const _WishSheet({required this.controller, required this.wish});

  final MobileConnectionController controller;
  final Map<String, dynamic> wish;

  @override
  State<_WishSheet> createState() => _WishSheetState();
}

class _WishSheetState extends State<_WishSheet> {
  int _wait = 7;
  bool _busy = false;
  bool _confirmDelete = false;
  String? _error;

  /// Schickt die Entscheidung; [action] leer heißt löschen. Der Hinweis auf der
  /// Übersicht hängt am Wunsch, deshalb lädt sie danach neu.
  Future<void> _send(String? action) async {
    setState(() {
      _busy = true;
      _error = null;
    });
    final id = widget.wish['id'];
    final result = await widget.controller.request(
      action == null ? 'DELETE' : 'POST',
      action == null ? '$_path/$id' : '$_path/$id/$action',
      body: switch (action) {
        null => null,
        'wait' || 'reopen' => {'days': _wait},
        _ => const <String, dynamic>{},
      },
      reload: true,
    );
    if (!mounted) return;
    if (result.error == null) {
      Navigator.of(context).pop(result.data);
      return;
    }
    setState(() {
      _busy = false;
      _error = result.error;
    });
  }

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final wish = widget.wish;
    final open = wish['status'] == 'open';
    final budget = _budgetText(wish);
    return SafeArea(
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text('${wish['name']}', style: textTheme.titleLarge),
            const SizedBox(height: 4),
            Text(_euro(wish['cents']), style: textTheme.headlineSmall),
            const SizedBox(height: 8),
            Text(
              !open
                  ? '${_closedText(wish)}.'
                  : wish['due'] == true
                  ? 'Die Bedenkzeit ist um. Willst du es noch?'
                  : 'Bedenkzeit bis '
                        '${formatShortDate(wish['remind_on']?.toString() ?? '')}.',
              style: textTheme.bodyMedium,
            ),
            if (budget != null) Text(budget, style: textTheme.bodyMedium),
            const SizedBox(height: 16),
            if (open) ...[
              FilledButton(
                onPressed: _busy ? null : () => _send('drop'),
                child: const Text('Doch nicht'),
              ),
              const SizedBox(height: 8),
              OutlinedButton(
                onPressed: _busy ? null : () => _send('bought'),
                child: const Text('Gekauft'),
              ),
              const SizedBox(height: 16),
            ],
            _WaitPicker(
              label: open ? 'Noch warten' : 'Neue Bedenkzeit',
              days: _wait,
              onChanged: _busy ? null : (days) => setState(() => _wait = days),
            ),
            const SizedBox(height: 8),
            OutlinedButton(
              onPressed: _busy ? null : () => _send(open ? 'wait' : 'reopen'),
              child: Text(
                open ? 'Noch ${_days(_wait)} warten' : 'Zurück auf die Liste',
              ),
            ),
            if (_error != null) ...[
              const SizedBox(height: 10),
              Text(
                _error!,
                style: TextStyle(color: KlarColors.of(context).warn),
              ),
            ],
            const SizedBox(height: 8),
            TextButton(
              onPressed: _busy
                  ? null
                  : () => _confirmDelete
                        ? _send(null)
                        : setState(() => _confirmDelete = true),
              child: Text(_confirmDelete ? 'Wirklich löschen?' : 'Löschen'),
            ),
          ],
        ),
      ),
    );
  }
}
