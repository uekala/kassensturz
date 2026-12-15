import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/networking/mobile_models.dart';
import '../../core/widgets/klar_widgets.dart';
import 'category_sheet.dart';
import 'manage_sheets.dart';
import 'rules_section.dart';

/// Kategorien anlegen und umbenennen; eigene Regeln pflegen; ansehen und
/// vergessen, was Kassensturz aus Korrekturen gelernt hat.
class CategoriesPage extends StatefulWidget {
  const CategoriesPage({required this.controller, super.key});

  final MobileConnectionController controller;

  @override
  State<CategoriesPage> createState() => _CategoriesPageState();
}

class _CategoriesPageState extends State<CategoriesPage> {
  List<Map<String, dynamic>>? _learned;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final result = await widget.controller.readOnce((api) => api.learned());
    if (!mounted) return;
    final items = result.data?['items'];
    setState(() {
      _learned = items is List
          ? items.whereType<Map>().map(Map<String, dynamic>.from).toList()
          : null;
      _error = result.error;
    });
  }

  Future<void> _edit({ServerCategory? category, ServerCategory? parent}) {
    final controller = widget.controller;
    if (category != null && category.custom && controller.canMoveCategories) {
      return showCategorySheet(
        context,
        controller: controller,
        category: category,
      );
    }
    return showManageSheet(
      context,
      title: category != null
          ? 'Kategorie umbenennen'
          : parent == null
          ? 'Kategorie anlegen'
          : 'Unter „${parent.name}“ anlegen',
      fields: [
        ManageField(
          key: 'name',
          label: 'Name',
          initial: category?.name ?? '',
          required: true,
        ),
      ],
      onSave: (values) => controller.saveCategory(
        category?.id,
        values['name']! as String,
        parentId: parent?.id,
      ),
    );
  }

  Future<void> _forget(Map<String, dynamic> entry) async {
    final id = entry['id'];
    if (id is! int) return;
    final messenger = ScaffoldMessenger.of(context);
    final error = await widget.controller.forgetLearned(id);
    if (!mounted) return;
    messenger
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(error ?? 'Vergessen.')));
    if (error == null) await _load();
  }

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    return Scaffold(
      appBar: AppBar(title: const Text('Kategorien')),
      body: AnimatedBuilder(
        animation: widget.controller,
        builder: (context, _) {
          final all = widget.controller.categories;
          final tops = all
              .where((c) => c.parentId == null && c.kind != 'transfer')
              .toList();
          final learned = _learned;
          return ListView(
            padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
            children: [
              Text(
                widget.controller.canMoveCategories
                    ? 'Tippe auf eine Kategorie, um sie umzubenennen. Eigene '
                          'kannst du dort auch verschieben und löschen. Das '
                          'Plus legt eine Unterkategorie an.'
                    : 'Tippe auf eine Kategorie, um sie umzubenennen. Das '
                          'Plus legt eine Unterkategorie an.',
                style: textTheme.bodySmall,
              ),
              const SizedBox(height: 8),
              Align(
                alignment: Alignment.centerLeft,
                child: OutlinedButton.icon(
                  onPressed: _edit,
                  icon: const Icon(Icons.add_rounded, size: 18),
                  label: const Text('Kategorie anlegen'),
                ),
              ),
              const SizedBox(height: 8),
              for (final top in tops) ...[
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  title: Text(top.name, style: textTheme.titleMedium),
                  onTap: () => _edit(category: top),
                  trailing: IconButton(
                    tooltip: 'Unterkategorie zu ${top.name}',
                    onPressed: () => _edit(parent: top),
                    icon: Icon(Icons.add_rounded, color: klar.mutedInk),
                  ),
                ),
                for (final child in all.where((c) => c.parentId == top.id))
                  ListTile(
                    dense: true,
                    contentPadding: const EdgeInsets.only(left: 16),
                    title: Text(child.name),
                    onTap: () => _edit(category: child),
                  ),
                const Divider(height: 1),
              ],
              if (widget.controller.canManageRules) ...[
                const SizedBox(height: 22),
                RulesSection(controller: widget.controller),
              ],
              const SizedBox(height: 22),
              const SectionTitle('Gelernt'),
              const SizedBox(height: 6),
              Text(
                'Das hat Kassensturz aus deinen Korrekturen gelernt. Stimmt '
                'eine Zuordnung nicht mehr, lass sie vergessen.',
                style: textTheme.bodySmall,
              ),
              if (learned == null && _error == null)
                const Padding(
                  padding: EdgeInsets.all(20),
                  child: Center(child: CircularProgressIndicator()),
                )
              else if (learned == null)
                QuietMessage(_error ?? 'Das ließ sich nicht laden.')
              else if (learned.isEmpty)
                const QuietMessage('Noch nichts gelernt.')
              else
                for (final entry in learned)
                  ListTile(
                    dense: true,
                    contentPadding: EdgeInsets.zero,
                    title: Text(entry['label']?.toString() ?? ''),
                    subtitle: Text(entry['category']?.toString() ?? '–'),
                    trailing: IconButton(
                      tooltip: 'Vergessen',
                      onPressed: () => _forget(entry),
                      icon: const Icon(Icons.delete_outline_rounded),
                    ),
                  ),
            ],
          );
        },
      ),
    );
  }
}
