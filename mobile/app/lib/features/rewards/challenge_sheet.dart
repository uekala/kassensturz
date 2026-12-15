import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/formatting.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/networking/mobile_models.dart';
import '../../core/networking/rewards.dart';

Future<void> showChallengeSheet(
  BuildContext context, {
  required MobileConnectionController controller,
}) => showModalBottomSheet<void>(
  context: context,
  isScrollControlled: true,
  showDragHandle: true,
  builder: (context) => Padding(
    padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
    child: ChallengeSheet(controller: controller),
  ),
);

/// Sieben Tage ab heute mit einem Limit in einer Kategorie.
class ChallengeSheet extends StatefulWidget {
  const ChallengeSheet({required this.controller, super.key});

  final MobileConnectionController controller;

  @override
  State<ChallengeSheet> createState() => _ChallengeSheetState();
}

class _ChallengeSheetState extends State<ChallengeSheet> {
  final _limit = TextEditingController();
  int? _category;
  bool _saving = false;
  String? _error;

  @override
  void dispose() {
    _limit.dispose();
    super.dispose();
  }

  void _take(ChallengeSuggestion suggestion) => setState(() {
    _category = suggestion.categoryId;
    _limit.text = '${suggestion.limitCents ~/ 100}';
    _error = null;
  });

  Future<void> _start() async {
    final limit = parseAmountToCents(_limit.text.trim());
    if (_category == null || limit == null || limit <= 0) {
      setState(() => _error = 'Wähle eine Kategorie und ein Limit.');
      return;
    }
    setState(() {
      _saving = true;
      _error = null;
    });
    final navigator = Navigator.of(context);
    final result = await widget.controller.request(
      'POST',
      '/api/v1/rewards/challenge',
      body: {'category_id': _category, 'limit_cents': limit},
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
  }

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final klar = KlarColors.of(context);
    final suggestions = widget.controller.rewards?.suggestions ?? const [];
    final categories = [
      for (final category in widget.controller.categories)
        if (category.kind == 'expense') category,
    ];
    return SafeArea(
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text('Neue Wochen-Challenge', style: textTheme.titleLarge),
            const SizedBox(height: 6),
            Text(
              'Sieben Tage ab heute. Bleib in einer Kategorie unter deinem '
              'Limit.',
              style: textTheme.bodyMedium,
            ),
            if (suggestions.isNotEmpty) ...[
              const SizedBox(height: 14),
              Text('Vorschläge', style: textTheme.labelMedium),
              for (final suggestion in suggestions)
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  title: Text(
                    '${suggestion.category}: höchstens '
                    '${formatEuro(suggestion.limitCents / 100)}',
                  ),
                  subtitle: Text(
                    'Sonst etwa ${formatEuro(suggestion.usualCents / 100)} '
                    'in der Woche',
                  ),
                  trailing: _category == suggestion.categoryId
                      ? Icon(Icons.check_rounded, color: klar.brand)
                      : null,
                  onTap: _saving ? null : () => _take(suggestion),
                ),
            ],
            const SizedBox(height: 14),
            DropdownButtonFormField<int>(
              key: ValueKey(_category),
              initialValue: _category,
              isExpanded: true,
              decoration: const InputDecoration(labelText: 'Kategorie'),
              items: [
                for (final category in categories)
                  DropdownMenuItem(
                    value: category.id,
                    child: Text(category.name),
                  ),
              ],
              onChanged: _saving
                  ? null
                  : (value) => setState(() => _category = value),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: _limit,
              enabled: !_saving,
              keyboardType: const TextInputType.numberWithOptions(
                decimal: true,
              ),
              decoration: const InputDecoration(
                labelText: 'Höchstens',
                suffixText: '€',
              ),
            ),
            if (_error != null) ...[
              const SizedBox(height: 10),
              Text(_error!, style: TextStyle(color: klar.warn, fontSize: 13)),
            ],
            const SizedBox(height: 16),
            SizedBox(
              width: double.infinity,
              child: FilledButton(
                onPressed: _saving ? null : _start,
                child: Text(_saving ? 'Einen Moment …' : 'Los geht’s'),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
