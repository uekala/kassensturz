import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/networking/mobile_models.dart';

/// Ein Feld in einem Pflege-Formular.
class ManageField {
  const ManageField({
    required this.key,
    required this.label,
    this.initial = '',
    this.amount = false,
    this.required = false,
  });

  final String key;
  final String label;
  final String initial;

  /// Ein Betrag in Euro; das Formular liefert ihn in Cent.
  final bool amount;
  final bool required;
}

/// Ein kleines Formular von unten: Titel, Felder, Speichern und auf Wunsch
/// Löschen. [onSave] bekommt Texte als String und Beträge als Cent (null, wenn
/// leer) und gibt null zurück oder die Meldung, die im Formular erscheint.
Future<void> showManageSheet(
  BuildContext context, {
  required String title,
  required List<ManageField> fields,
  required Future<String?> Function(Map<String, Object?> values) onSave,
  String done = 'Gespeichert.',
  String? deleteLabel,
  Future<String?> Function()? onDelete,
}) => showModalBottomSheet<void>(
  context: context,
  isScrollControlled: true,
  showDragHandle: true,
  builder: (context) => Padding(
    padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
    child: _ManageSheet(
      title: title,
      fields: fields,
      onSave: onSave,
      done: done,
      deleteLabel: deleteLabel,
      onDelete: onDelete,
    ),
  ),
);

class _ManageSheet extends StatefulWidget {
  const _ManageSheet({
    required this.title,
    required this.fields,
    required this.onSave,
    required this.done,
    this.deleteLabel,
    this.onDelete,
  });

  final String title;
  final List<ManageField> fields;
  final Future<String?> Function(Map<String, Object?> values) onSave;
  final String done;
  final String? deleteLabel;
  final Future<String?> Function()? onDelete;

  @override
  State<_ManageSheet> createState() => _ManageSheetState();
}

class _ManageSheetState extends State<_ManageSheet> {
  late final List<TextEditingController> _inputs = [
    for (final field in widget.fields)
      TextEditingController(text: field.initial),
  ];
  bool _saving = false;
  String? _error;

  @override
  void dispose() {
    for (final input in _inputs) {
      input.dispose();
    }
    super.dispose();
  }

  Future<void> _run(Future<String?> Function() call, String done) async {
    setState(() {
      _saving = true;
      _error = null;
    });
    final navigator = Navigator.of(context);
    final messenger = ScaffoldMessenger.maybeOf(context);
    final error = await call();
    if (!mounted) return;
    if (error != null) {
      setState(() {
        _saving = false;
        _error = error;
      });
      return;
    }
    navigator.pop();
    messenger
      ?..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(done)));
  }

  Future<void> _save() async {
    final values = <String, Object?>{};
    for (var index = 0; index < widget.fields.length; index++) {
      final field = widget.fields[index];
      final text = _inputs[index].text.trim();
      if (text.isEmpty) {
        if (field.required) {
          setState(() => _error = '${field.label}: Bitte ausfüllen.');
          return;
        }
        values[field.key] = field.amount ? null : '';
        continue;
      }
      if (!field.amount) {
        values[field.key] = text;
        continue;
      }
      final zero = RegExp(r'^0+([.,]0{1,2})?$').hasMatch(text);
      final cents = zero ? 0 : parseAmountToCents(text);
      if (cents == null) {
        setState(() => _error = '${field.label}: Bitte einen Betrag eingeben.');
        return;
      }
      values[field.key] = cents;
    }
    await _run(() => widget.onSave(values), widget.done);
  }

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final klar = KlarColors.of(context);
    final delete = widget.onDelete;
    return SafeArea(
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(widget.title, style: textTheme.titleLarge),
            for (var index = 0; index < widget.fields.length; index++) ...[
              const SizedBox(height: 12),
              TextField(
                controller: _inputs[index],
                enabled: !_saving,
                autofocus: index == 0,
                maxLength: widget.fields[index].amount ? 14 : 60,
                keyboardType: widget.fields[index].amount
                    ? const TextInputType.numberWithOptions(decimal: true)
                    : TextInputType.text,
                textCapitalization: TextCapitalization.sentences,
                decoration: InputDecoration(
                  labelText: widget.fields[index].label,
                  suffixText: widget.fields[index].amount ? '€' : null,
                  counterText: '',
                ),
              ),
            ],
            if (_error != null) ...[
              const SizedBox(height: 10),
              Text(_error!, style: TextStyle(color: klar.warn, fontSize: 13)),
            ],
            const SizedBox(height: 16),
            SizedBox(
              width: double.infinity,
              child: FilledButton(
                onPressed: _saving ? null : _save,
                child: Text(_saving ? 'Einen Moment …' : 'Speichern'),
              ),
            ),
            if (delete != null)
              Center(
                child: TextButton(
                  onPressed: _saving
                      ? null
                      : () => _run(delete, 'Gelöscht.'),
                  child: Text(widget.deleteLabel ?? 'Löschen'),
                ),
              ),
          ],
        ),
      ),
    );
  }
}

/// Sparziel anlegen ([goal] ist null) oder ändern.
Future<void> showGoalSheet(
  BuildContext context,
  MobileConnectionController controller, {
  Map<String, dynamic>? goal,
}) {
  String euros(Object? cents) => cents is int && cents > 0
      ? (cents / 100).toStringAsFixed(2).replaceAll('.', ',')
      : '';
  final id = goal?['id'] is int ? goal!['id'] as int : null;
  return showManageSheet(
    context,
    title: id == null ? 'Sparziel anlegen' : 'Sparziel ändern',
    fields: [
      ManageField(
        key: 'name',
        label: 'Wofür',
        initial: goal?['name']?.toString() ?? '',
        required: true,
      ),
      ManageField(
        key: 'target_cents',
        label: 'Zielbetrag',
        initial: euros(goal?['target_cents']),
        amount: true,
        required: true,
      ),
      ManageField(
        key: 'saved_cents',
        label: 'Schon gespart',
        initial: euros(goal?['saved_cents']),
        amount: true,
      ),
    ],
    onSave: (values) => controller.saveGoal(id, {
      'name': values['name'],
      'target_cents': values['target_cents'],
      'saved_cents': values['saved_cents'] ?? 0,
    }),
    deleteLabel: 'Sparziel löschen',
    onDelete: id == null ? null : () => controller.deleteGoal(id),
  );
}
