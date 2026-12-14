import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/formatting.dart';
import '../../core/networking/mobile_connection_controller.dart';

/// Öffnet das Blatt, das die Budgets nach einer Strategie wie 50/30/20 aufteilt.
Future<void> showStrategySheet(
  BuildContext context, {
  required MobileConnectionController controller,
}) => showModalBottomSheet<void>(
  context: context,
  isScrollControlled: true,
  showDragHandle: true,
  builder: (context) => StrategySheet(controller: controller),
);

/// Vorlage wählen, Vorschlag ansehen, übernehmen. Darunter Plan gegen Ist der
/// laufenden Periode und wohin der Spar-Anteil fließt.
class StrategySheet extends StatefulWidget {
  const StrategySheet({required this.controller, super.key});

  final MobileConnectionController controller;

  @override
  State<StrategySheet> createState() => _StrategySheetState();
}

class _StrategySheetState extends State<StrategySheet> {
  Map<String, dynamic>? _info;
  Map<String, dynamic>? _plan;
  String _template = 'ausgewogen';
  String? _error;
  bool _saving = false;
  bool _keepFixed = true;
  // Einmal: Festbeträge über dem Einkommen → Haken lösen, sonst bleibt die Überplanung.
  bool _releasedFixed = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final result = await widget.controller.readOnce(
      (api) => api.budgetStrategy(),
    );
    if (!mounted) return;
    final chosen = result.data?['chosen'];
    final templates = result.data?['templates'];
    setState(() {
      _info = result.data;
      _error = result.error;
      if (chosen is Map &&
          templates is Map &&
          templates.containsKey(chosen['template'])) {
        _template = chosen['template'].toString();
      }
    });
    await _preview();
  }

  Future<void> _preview() async {
    final template = _template;
    final keep = _keepFixed;
    final result = await widget.controller.readOnce(
      (api) => api.budgetStrategyPlan(template, keepFixed: keep),
    );
    if (!mounted || template != _template || keep != _keepFixed) return;
    final plan = result.data;
    if (plan != null &&
        plan['fixed_over_income'] == true &&
        keep &&
        !_releasedFixed) {
      setState(() {
        _releasedFixed = true;
        _keepFixed = false;
        _plan = null;
        _error = result.error;
      });
      await _preview();
      return;
    }
    setState(() {
      _plan = plan;
      _error = result.error;
    });
  }

  Future<void> _apply() async {
    setState(() {
      _saving = true;
      _error = null;
    });
    final error = await widget.controller.applyBudgetStrategy(
      _template,
      keepFixed: _keepFixed,
    );
    if (!mounted) return;
    if (error != null) {
      setState(() {
        _saving = false;
        _error = error;
      });
      return;
    }
    final messenger = ScaffoldMessenger.maybeOf(context);
    Navigator.of(context).pop();
    messenger?.showSnackBar(
      const SnackBar(content: Text('Budgets aufgeteilt')),
    );
    await widget.controller.loadFinancialData();
  }

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    final templates = _info?['templates'];
    final groups = _info?['groups'];
    final plan = _plan;
    return SafeArea(
      child: SizedBox(
        height: MediaQuery.sizeOf(context).height * 0.85,
        child: ListView(
          padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
          children: [
            Text('Budgets automatisch aufteilen', style: textTheme.titleLarge),
            const SizedBox(height: 6),
            Text(
              'Verteilt dein Einkommen auf Bedarf, Wünsche und Sparen. In '
              'einer Gruppe zählen deine Ausgaben der letzten drei Monate.',
              style: textTheme.bodySmall,
            ),
            const SizedBox(height: 14),
            if (templates is Map)
              SegmentedButton<String>(
                segments: [
                  for (final entry in templates.entries)
                    ButtonSegment(
                      value: entry.key.toString(),
                      label: Text(_templateLabel(entry.value)),
                    ),
                ],
                selected: {_template},
                onSelectionChanged: _saving
                    ? null
                    : (selection) {
                        setState(() {
                          _template = selection.first;
                          _plan = null;
                        });
                        _preview();
                      },
              ),
            if (plan != null && _int(plan['fixed_count']) > 0)
              SwitchListTile(
                contentPadding: EdgeInsets.zero,
                value: _keepFixed,
                onChanged: _saving
                    ? null
                    : (value) {
                        setState(() {
                          _keepFixed = value;
                          _plan = null;
                        });
                        _preview();
                      },
                title: const Text('Festbeträge behalten'),
                subtitle: Text(
                  'Aus: Auch Budgets mit festem Betrag werden neu als Anteil '
                  'aufgeteilt.',
                  style: textTheme.bodySmall,
                ),
              ),
            if (_error != null) ...[
              const SizedBox(height: 10),
              Text(
                _error!,
                style: textTheme.bodySmall?.copyWith(color: klar.warn),
              ),
            ],
            const SizedBox(height: 14),
            if (plan == null && _error == null)
              const Center(child: CircularProgressIndicator())
            else if (plan != null) ...[
              for (final hint in _list(plan['hints']))
                Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: Text(
                    hint.toString(),
                    style: textTheme.bodySmall?.copyWith(color: klar.warn),
                  ),
                ),
              Text(
                '${_incomeLabel(plan['income_mode'])}: '
                '${_euro(plan['income_cents'])}'
                '${plan['estimated'] == true ? ' (geschätzt)' : ''}',
                style: textTheme.bodyMedium,
              ),
              for (final row in _list(plan['categories']).whereType<Map>())
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  dense: true,
                  title: Text(
                    '${row['name'] ?? ''}${row['fixed'] == true ? ' · fest' : ''}',
                  ),
                  subtitle: Text(
                    '${_groupName(groups, row['group'])} · bisher '
                    '${_euro(row['avg_cents'])} im Monat',
                  ),
                  trailing: Text(
                    '${_percent(row['share_bp'])} · '
                    '${_euro(row['budget_cents'])}',
                  ),
                ),
              const SizedBox(height: 12),
              FilledButton(
                onPressed: _saving ? null : _apply,
                child: Text(_saving ? 'Speichert …' : 'Übernehmen'),
              ),
            ],
            ..._review(context, _info),
          ],
        ),
      ),
    );
  }

  List<Widget> _review(BuildContext context, Map<String, dynamic>? info) {
    final review = info?['review'];
    if (review is! Map) return const [];
    final textTheme = Theme.of(context).textTheme;
    final savings = info?['savings_plan'];
    return [
      const SizedBox(height: 24),
      Text('Plan und Ist', style: textTheme.titleMedium),
      for (final group in _list(review['groups']).whereType<Map>())
        ListTile(
          contentPadding: EdgeInsets.zero,
          dense: true,
          title: Text(group['name']?.toString() ?? ''),
          subtitle: Text('${_euro(group['spent_cents'])} ausgegeben'),
          trailing: Text(
            '${_percent(group['actual_bp'])} · Plan '
            '${_percent(group['plan_bp'])}',
          ),
        ),
      if (savings is Map) ...[
        const SizedBox(height: 12),
        Text(
          'Spar-Anteil: ${_euro(savings['budget_cents'])}',
          style: textTheme.titleSmall,
        ),
        for (final goal in _list(savings['goals']).whereType<Map>())
          ListTile(
            contentPadding: EdgeInsets.zero,
            dense: true,
            title: Text(goal['name']?.toString() ?? ''),
            trailing: Text(_euro(goal['cents'])),
          ),
        ListTile(
          contentPadding: EdgeInsets.zero,
          dense: true,
          title: const Text('Investieren'),
          trailing: Text(_euro(savings['invest_cents'])),
        ),
      ],
    ];
  }
}

String _incomeLabel(Object? mode) =>
    mode == 'periode' ? 'Einkommen der Periode' : 'Regelmäßiges Einkommen';

int _int(Object? value) => value is int ? value : 0;

List<dynamic> _list(Object? value) => value is List ? value : const [];

String _euro(Object? cents) => formatEuro((cents is int ? cents : 0) / 100);

String _percent(Object? bp) {
  if (bp is! int) return '–';
  final text = (bp / 100).toStringAsFixed(2).replaceAll('.', ',');
  return '${text.replaceFirst(RegExp(r',?0+$'), '')} %';
}

String _templateLabel(Object? template) {
  if (template is! Map) return '';
  final shares = template['shares'];
  final name = template['name']?.toString() ?? '';
  if (shares is! Map) return name;
  final split = shares.values.map((v) => v is int ? v ~/ 100 : 0).join('/');
  return '$name\n$split';
}

String _groupName(Object? groups, Object? key) =>
    groups is Map ? (groups[key]?.toString() ?? '') : '';
