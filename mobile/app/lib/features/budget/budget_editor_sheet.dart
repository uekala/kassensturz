import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/networking/mobile_models.dart';

/// Öffnet das Blatt zum Setzen, Ändern oder Entfernen eines Monatsbudgets.
///
/// Ohne [categoryId] wählt der Nutzer zuerst eine Ausgabenkategorie, die noch kein
/// Budget hat.
Future<void> showBudgetEditor(
  BuildContext context, {
  required MobileConnectionController controller,
  int? categoryId,
  String? categoryName,
  int? limitCents,
  int? shareBp,
  bool? brake,
  bool own = false,
}) => showModalBottomSheet<void>(
  context: context,
  isScrollControlled: true,
  showDragHandle: true,
  builder: (context) => Padding(
    padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
    child: BudgetEditorSheet(
      controller: controller,
      categoryId: categoryId,
      categoryName: categoryName,
      limitCents: limitCents,
      shareBp: shareBp,
      brake: brake,
      own: own,
    ),
  ),
);

class BudgetEditorSheet extends StatefulWidget {
  const BudgetEditorSheet({
    required this.controller,
    this.categoryId,
    this.categoryName,
    this.limitCents,
    this.shareBp,
    this.brake,
    this.own = false,
    super.key,
  });

  final MobileConnectionController controller;
  final int? categoryId;
  final String? categoryName;
  final int? limitCents;

  /// Anteil am Einkommen in Hundertstel Prozent, wenn das Budget ein Anteil ist.
  final int? shareBp;

  /// Ob nach jedem Kauf eine Mitteilung kommt; null, wenn der Server das nicht kennt.
  final bool? brake;

  /// True für ein Budget dieser Person, das nur eigene Konten zählt.
  final bool own;

  @override
  State<BudgetEditorSheet> createState() => _BudgetEditorSheetState();
}

class _BudgetEditorSheetState extends State<BudgetEditorSheet> {
  final _form = GlobalKey<FormState>();
  late final TextEditingController _amount;
  late final TextEditingController _percent;
  late bool _share;
  int? _categoryId;
  late bool _brake = widget.brake ?? false;
  bool _saving = false;
  String? _error;

  bool get _isNew => widget.categoryId == null;

  bool get _showBrake =>
      !_isNew && widget.brake != null && widget.controller.canSetBudgetBrake;

  @override
  void initState() {
    super.initState();
    _categoryId = widget.categoryId;
    final cents = widget.limitCents;
    _amount = TextEditingController(
      text: cents == null ? '' : _plainAmount(cents),
    );
    final share = widget.own ? null : widget.shareBp;
    _share = share != null;
    _percent = TextEditingController(
      text: share == null ? '' : _plainPercent(share),
    );
  }

  @override
  void dispose() {
    _amount.dispose();
    _percent.dispose();
    super.dispose();
  }

  /// Ausgabenkategorien, die noch ein Budget bekommen können. Ein eigenes Budget darf
  /// neben einem gemeinsamen stehen, deshalb fallen diese nicht weg.
  List<ServerCategory> get _choices {
    final free = <ServerCategory>[];
    for (final category in widget.controller.categories) {
      if (category.kind != 'expense') continue;
      if (widget.own || category.budgetCents == null) free.add(category);
    }
    free.sort((a, b) => a.name.compareTo(b.name));
    return free;
  }

  Future<void> _save(int? cents) => _run(
    (id) => widget.controller.setBudget(id, cents, own: widget.own),
    removed: cents == null,
  );

  Future<void> _saveShare(int shareBp) => _run(
    (id) => widget.controller.setBudgetShare(id, shareBp),
    removed: false,
  );

  Future<void> _run(
    Future<String?> Function(int categoryId) call, {
    required bool removed,
  }) async {
    final categoryId = _categoryId;
    if (categoryId == null) return;
    setState(() {
      _saving = true;
      _error = null;
    });
    var error = await call(categoryId);
    if (error == null && !removed && _showBrake && _brake != widget.brake) {
      error = (await widget.controller.request(
        'PUT',
        '/api/v1/budgets/$categoryId/brake',
        body: {'on': _brake},
        reload: true,
      )).error;
    }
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
      SnackBar(
        content: Text(removed ? 'Budget entfernt' : 'Budget gespeichert'),
      ),
    );
  }

  void _submit() {
    if (!(_form.currentState?.validate() ?? false)) return;
    final share = _parsePercent(_percent.text);
    if (_share && share != null) {
      _saveShare(share);
    } else {
      _save(parseAmountToCents(_amount.text));
    }
  }

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    final choices = _choices;

    return SafeArea(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
        child: Form(
          key: _form,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(
                _isNew
                    ? 'Budget anlegen'
                    : 'Budget ${widget.categoryName ?? ''}',
                style: textTheme.titleLarge,
              ),
              const SizedBox(height: 6),
              Text(
                'Gilt für jeden Monat. Ausgaben in Unterkategorien zählen mit.',
                style: textTheme.bodySmall,
              ),
              const SizedBox(height: 18),
              if (_isNew) ...[
                if (choices.isEmpty)
                  Text(
                    'Alle Ausgabenkategorien haben schon ein Budget.',
                    style: textTheme.bodyMedium,
                  )
                else
                  DropdownButtonFormField<int>(
                    initialValue: _categoryId,
                    decoration: const InputDecoration(labelText: 'Kategorie'),
                    items: [
                      for (final category in choices)
                        DropdownMenuItem(
                          value: category.id,
                          child: Text(category.name),
                        ),
                    ],
                    onChanged: _saving
                        ? null
                        : (value) => setState(() => _categoryId = value),
                    validator: (value) =>
                        value == null ? 'Bitte eine Kategorie wählen.' : null,
                  ),
                const SizedBox(height: 14),
              ],
              if (!widget.own)
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Anteil am Einkommen'),
                  subtitle: const Text('Prozent der Einkommen statt Betrag'),
                  value: _share,
                  onChanged: _saving
                      ? null
                      : (value) => setState(() => _share = value),
                ),
              if (_share)
                TextFormField(
                  controller: _percent,
                  enabled: !_saving,
                  autofocus: !_isNew,
                  keyboardType: const TextInputType.numberWithOptions(
                    decimal: true,
                  ),
                  decoration: const InputDecoration(
                    labelText: 'Anteil in Prozent',
                    hintText: 'z. B. 30',
                  ),
                  validator: (value) => _parsePercent(value ?? '') == null
                      ? 'Bitte einen Anteil von 0 bis 100 eingeben.'
                      : null,
                  onFieldSubmitted: (_) => _submit(),
                )
              else
                TextFormField(
                  controller: _amount,
                  enabled: !_saving,
                  autofocus: !_isNew,
                  keyboardType: const TextInputType.numberWithOptions(
                    decimal: true,
                  ),
                  decoration: const InputDecoration(
                    labelText: 'Betrag pro Monat in Euro',
                    hintText: '0,00',
                  ),
                  validator: (value) => parseAmountToCents(value ?? '') == null
                      ? 'Bitte einen Betrag größer als 0 eingeben.'
                      : null,
                  onFieldSubmitted: (_) => _submit(),
                ),
              if (_showBrake)
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Nach jedem Kauf melden'),
                  subtitle: const Text('Was noch übrig ist, und für wie lange'),
                  value: _brake,
                  onChanged: _saving
                      ? null
                      : (value) => setState(() => _brake = value),
                ),
              if (_error != null) ...[
                const SizedBox(height: 10),
                Text(
                  _error!,
                  style: textTheme.bodySmall?.copyWith(color: klar.warn),
                ),
              ],
              const SizedBox(height: 20),
              FilledButton(
                onPressed: _saving || (_isNew && choices.isEmpty)
                    ? null
                    : _submit,
                child: Text(_saving ? 'Speichert …' : 'Speichern'),
              ),
              if (!_isNew) ...[
                const SizedBox(height: 8),
                TextButton(
                  onPressed: _saving ? null : () => _save(null),
                  style: TextButton.styleFrom(foregroundColor: klar.warn),
                  child: const Text('Budget entfernen'),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

String _plainAmount(int cents) {
  final euros = cents ~/ 100;
  final rest = cents % 100;
  return rest == 0 ? '$euros' : '$euros,${rest.toString().padLeft(2, '0')}';
}

/// Prozent mit Komma oder Punkt, bis zu zwei Nachkommastellen, als Hundertstel.
int? _parsePercent(String text) {
  final value = double.tryParse(text.trim().replaceAll(',', '.'));
  if (value == null || value < 0 || value > 100) return null;
  return (value * 100).round();
}

String _plainPercent(int shareBp) {
  final text = (shareBp / 100).toStringAsFixed(2).replaceAll('.', ',');
  return text.replaceFirst(RegExp(r',?0+$'), '');
}
