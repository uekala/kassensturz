import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/networking/mobile_models.dart';

/// Eine selbst angelegte Kategorie umbenennen, verschieben oder löschen.
Future<void> showCategorySheet(
  BuildContext context, {
  required MobileConnectionController controller,
  required ServerCategory category,
}) => showModalBottomSheet<void>(
  context: context,
  isScrollControlled: true,
  showDragHandle: true,
  builder: (context) => Padding(
    padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
    child: CategorySheet(controller: controller, category: category),
  ),
);

class CategorySheet extends StatefulWidget {
  const CategorySheet({
    required this.controller,
    required this.category,
    super.key,
  });

  final MobileConnectionController controller;
  final ServerCategory category;

  @override
  State<CategorySheet> createState() => _CategorySheetState();
}

class _CategorySheetState extends State<CategorySheet> {
  late final _name = TextEditingController(text: widget.category.name);

  /// 0 steht für keine: Die Kategorie ist selbst eine Oberkategorie.
  late int _parent = widget.category.parentId ?? 0;
  bool _saving = false;
  String? _error;

  String get _path => '/api/v1/categories/${widget.category.id}';

  List<ServerCategory> get _tops => [
    for (final top in widget.controller.categories)
      if (top.parentId == null &&
          top.kind == widget.category.kind &&
          top.id != widget.category.id)
        top,
  ];

  bool get _hasChildren => widget.controller.categories.any(
    (child) => child.parentId == widget.category.id,
  );

  /// Wohin die Buchungen beim Löschen gehen.
  String get _heir {
    for (final top in _tops) {
      if (top.id == widget.category.parentId) return top.name;
    }
    return widget.category.kind == 'income'
        ? 'Sonstige Einnahmen'
        : 'Sonstiges';
  }

  @override
  void dispose() {
    _name.dispose();
    super.dispose();
  }

  Future<void> _send(
    String method,
    Map<String, dynamic>? body,
    String done,
  ) async {
    setState(() {
      _saving = true;
      _error = null;
    });
    final navigator = Navigator.of(context);
    final messenger = ScaffoldMessenger.maybeOf(context);
    final result = await widget.controller.request(
      method,
      _path,
      body: body,
      reload: true,
    );
    if (!mounted) return;
    if (result.error != null) {
      setState(() {
        _saving = false;
        _error = result.error;
      });
      return;
    }
    navigator.pop();
    messenger
      ?..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(done)));
  }

  Future<void> _save() async {
    final name = _name.text.trim();
    if (name.isEmpty) {
      setState(() => _error = 'Bitte gib der Kategorie einen Namen.');
      return;
    }
    final changes = <String, dynamic>{
      if (name != widget.category.name) 'name': name,
      if (_parent != (widget.category.parentId ?? 0))
        'parent_id': _parent == 0 ? null : _parent,
    };
    if (changes.isEmpty) {
      Navigator.of(context).pop();
      return;
    }
    await _send('PATCH', changes, 'Gespeichert.');
  }

  Future<void> _delete() async {
    final sure = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('Kategorie löschen?'),
        content: Text(
          'Die Buchungen und Regeln von „${widget.category.name}“ gehen an '
          '„$_heir“. Das lässt sich nicht rückgängig machen.',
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
    if (sure != true || !mounted) return;
    await _send('DELETE', null, 'Kategorie gelöscht.');
  }

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final klar = KlarColors.of(context);
    return SafeArea(
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text('Kategorie bearbeiten', style: textTheme.titleLarge),
            const SizedBox(height: 14),
            TextField(
              controller: _name,
              enabled: !_saving,
              maxLength: 60,
              textCapitalization: TextCapitalization.sentences,
              decoration: const InputDecoration(
                labelText: 'Name',
                counterText: '',
              ),
            ),
            const SizedBox(height: 12),
            if (_hasChildren)
              Text(
                'Sie hat Unterkategorien und bleibt deshalb Oberkategorie.',
                style: textTheme.bodySmall,
              )
            else ...[
              DropdownButtonFormField<int>(
                initialValue: _parent,
                isExpanded: true,
                decoration: const InputDecoration(labelText: 'Gehört zu'),
                items: [
                  const DropdownMenuItem(
                    value: 0,
                    child: Text('Keiner, eigene Oberkategorie'),
                  ),
                  for (final top in _tops)
                    DropdownMenuItem(value: top.id, child: Text(top.name)),
                ],
                onChanged: _saving
                    ? null
                    : (value) => setState(() => _parent = value ?? 0),
              ),
              const SizedBox(height: 8),
              Text(
                'Beim Verschieben behalten alle Buchungen diese Kategorie.',
                style: textTheme.bodySmall,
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
            Center(
              child: TextButton(
                onPressed: _saving ? null : _delete,
                style: TextButton.styleFrom(foregroundColor: klar.warn),
                child: const Text('Kategorie löschen'),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
