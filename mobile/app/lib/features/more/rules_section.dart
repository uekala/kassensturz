import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/networking/mobile_api_client.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/networking/mobile_models.dart';
import '../../core/widgets/klar_widgets.dart';

/// Wie eine Regel heißt, in einer Zeile: wo gesucht wird und für welche
/// Richtung, dazu die Kategorie.
String ruleSummary(Map<String, dynamic> rule) {
  final category = rule['category'];
  final target = rule['transfer'] == true
      ? 'Umbuchung'
      : category is Map && category['name'] is String
      ? category['name'] as String
      : 'keine Kategorie';
  final parts = <String>[
    '→ $target',
    if (rule['field'] == 'counterparty') 'nur Empfänger',
    if (rule['field'] == 'purpose') 'nur Verwendungszweck',
    if (rule['sign'] == 'out') 'nur Ausgaben',
    if (rule['sign'] == 'in') 'nur Einnahmen',
    if (rule['enabled'] != true) 'aus',
  ];
  return parts.join(' · ');
}

String _recategorizedText(String done, int count) => count == 0
    ? done
    : count == 1
    ? '$done Eine Buchung neu zugeordnet.'
    : '$done $count Buchungen neu zugeordnet.';

/// Die eigenen Regeln: ansehen, anlegen, an- und ausschalten, löschen. Eine
/// Regel geht dem Gelernten und der eingebauten Erkennung vor.
class RulesSection extends StatefulWidget {
  const RulesSection({required this.controller, super.key});

  final MobileConnectionController controller;

  @override
  State<RulesSection> createState() => _RulesSectionState();
}

class _RulesSectionState extends State<RulesSection> {
  List<Map<String, dynamic>>? _rules;
  String? _error;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final result = await widget.controller.readOnce((api) => api.rules());
    if (!mounted) return;
    final items = result.data?['items'];
    setState(() {
      _rules = items is List
          ? items.whereType<Map>().map(Map<String, dynamic>.from).toList()
          : null;
      _error = result.error;
    });
  }

  Future<void> _change(
    Future<Map<String, dynamic>> Function(MobileApiClient api) call,
    String done,
  ) async {
    final messenger = ScaffoldMessenger.of(context);
    setState(() => _busy = true);
    final result = await widget.controller.changeRule(call);
    if (!mounted) return;
    setState(() => _busy = false);
    messenger
      ..hideCurrentSnackBar()
      ..showSnackBar(
        SnackBar(
          content: Text(
            result.error ?? _recategorizedText(done, result.recategorized),
          ),
        ),
      );
    if (result.error == null) await _load();
  }

  Future<void> _add() async {
    final saved = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (_) => RuleSheet(controller: widget.controller),
    );
    if (saved == true && mounted) await _load();
  }

  Future<void> _delete(Map<String, dynamic> rule) async {
    final id = rule['id'];
    if (id is! int) return;
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('Regel löschen?'),
        content: Text(
          '„${rule['pattern']}“ ordnet dann nichts mehr zu. Kassensturz '
          'sortiert die betroffenen Buchungen neu.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(dialogContext).pop(false),
            child: const Text('Abbrechen'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(dialogContext).pop(true),
            child: const Text('Löschen'),
          ),
        ],
      ),
    );
    if (confirmed != true) return;
    await _change((api) => api.deleteRule(id), 'Gelöscht.');
  }

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final rules = _rules;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const SectionTitle('Regeln'),
        const SizedBox(height: 6),
        Text(
          'Eine Regel ordnet jede Buchung, in der der Suchbegriff vorkommt, '
          'einer Kategorie zu. Sie geht dem Gelernten vor.',
          style: textTheme.bodySmall,
        ),
        const SizedBox(height: 8),
        Align(
          alignment: Alignment.centerLeft,
          child: OutlinedButton.icon(
            onPressed: _busy ? null : _add,
            icon: const Icon(Icons.add_rounded, size: 18),
            label: const Text('Regel anlegen'),
          ),
        ),
        if (_busy) const LinearProgressIndicator(minHeight: 2),
        if (rules == null && _error == null)
          const Padding(
            padding: EdgeInsets.all(20),
            child: Center(child: CircularProgressIndicator()),
          )
        else if (rules == null)
          QuietMessage(_error ?? 'Das ließ sich nicht laden.')
        else if (rules.isEmpty)
          const QuietMessage('Noch keine eigenen Regeln.')
        else
          for (final rule in rules)
            ListTile(
              dense: true,
              contentPadding: EdgeInsets.zero,
              title: Text('„${rule['pattern']}“'),
              subtitle: Text(ruleSummary(rule)),
              trailing: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Switch(
                    value: rule['enabled'] == true,
                    onChanged: _busy || rule['id'] is! int
                        ? null
                        : (on) => _change(
                            (api) => api.setRuleEnabled(rule['id'] as int, on),
                            on ? 'Eingeschaltet.' : 'Ausgeschaltet.',
                          ),
                  ),
                  IconButton(
                    tooltip: 'Regel löschen',
                    onPressed: _busy ? null : () => _delete(rule),
                    icon: const Icon(Icons.delete_outline_rounded),
                  ),
                ],
              ),
            ),
      ],
    );
  }
}

/// Eine Regel anlegen: Suchbegriff, Kategorie und auf Wunsch nur Ausgaben
/// oder nur Einnahmen.
class RuleSheet extends StatefulWidget {
  const RuleSheet({required this.controller, this.pattern = '', super.key});

  final MobileConnectionController controller;

  /// Vorschlag für den Suchbegriff, etwa der Empfänger einer Buchung.
  final String pattern;

  @override
  State<RuleSheet> createState() => _RuleSheetState();
}

class _RuleSheetState extends State<RuleSheet> {
  late final _pattern = TextEditingController(text: widget.pattern);
  ServerCategory? _category;
  String _sign = 'any';
  bool _saving = false;
  String? _error;

  @override
  void dispose() {
    _pattern.dispose();
    super.dispose();
  }

  Future<void> _pickCategory() async {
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
    if (picked != null) setState(() => _category = picked);
  }

  Future<void> _save() async {
    final pattern = _pattern.text.trim();
    final category = _category;
    if (pattern.isEmpty) {
      setState(() => _error = 'Bitte einen Suchbegriff eingeben.');
      return;
    }
    if (category == null) {
      setState(() => _error = 'Bitte eine Kategorie wählen.');
      return;
    }
    setState(() {
      _saving = true;
      _error = null;
    });
    final messenger = ScaffoldMessenger.of(context);
    final navigator = Navigator.of(context);
    final result = await widget.controller.changeRule(
      (api) => api.createRule(
        pattern: pattern,
        categoryId: category.id,
        sign: _sign,
      ),
    );
    if (!mounted) return;
    if (result.error != null) {
      setState(() {
        _saving = false;
        _error = result.error;
      });
      return;
    }
    navigator.pop(true);
    messenger.showSnackBar(
      SnackBar(
        content: Text(
          _recategorizedText('Regel angelegt.', result.recategorized),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final category = _category;
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text('Regel anlegen', style: textTheme.titleLarge),
            const SizedBox(height: 12),
            TextField(
              controller: _pattern,
              enabled: !_saving,
              autofocus: widget.pattern.isEmpty,
              maxLength: 80,
              decoration: const InputDecoration(
                labelText: 'Wenn das vorkommt',
                helperText: 'In Empfänger oder Verwendungszweck',
                counterText: '',
              ),
            ),
            const SizedBox(height: 14),
            OutlinedButton.icon(
              onPressed: _saving ? null : _pickCategory,
              icon: const Icon(Icons.category_outlined, size: 18),
              label: Text(category?.name ?? 'Kategorie wählen'),
            ),
            const SizedBox(height: 14),
            SegmentedButton<String>(
              segments: const [
                ButtonSegment(value: 'any', label: Text('Alle')),
                ButtonSegment(value: 'out', label: Text('Ausgaben')),
                ButtonSegment(value: 'in', label: Text('Einnahmen')),
              ],
              selected: {_sign},
              onSelectionChanged: _saving
                  ? null
                  : (selection) => setState(() => _sign = selection.first),
            ),
            if (_error != null) ...[
              const SizedBox(height: 10),
              Text(
                _error!,
                style: textTheme.bodySmall?.copyWith(
                  color: KlarColors.of(context).warn,
                ),
              ),
            ],
            const SizedBox(height: 16),
            FilledButton(
              onPressed: _saving ? null : _save,
              child: Text(_saving ? 'Wird gespeichert …' : 'Speichern'),
            ),
          ],
        ),
      ),
    );
  }
}
