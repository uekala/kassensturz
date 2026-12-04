import 'package:material_ui/material_ui.dart';

import '../../core/formatting.dart';
import '../../core/widgets/klar_widgets.dart';

List<Map<String, dynamic>> _maps(dynamic value) {
  if (value is! List) return const [];
  return value.whereType<Map>().map(Map<String, dynamic>.from).toList();
}

int _int(dynamic value) => value is int ? value : 0;

String _euro(int cents) => formatEuro(cents / 100);

/// Eine Zeile je Empfänger: „Neuer Laden 90,00 € · neu“ oder „… · sonst 20,00 €“.
String whyReasonText(Map<String, dynamic> reason) {
  final name = reason['name']?.toString() ?? 'Ohne Empfänger';
  final count = _int(reason['count']);
  final times = count > 1 ? ', $count Zahlungen' : '';
  final usual = reason['new'] == true
      ? 'neu'
      : 'sonst ${_euro(_int(reason['usual_cents']))}';
  return '$name ${_euro(_int(reason['cents']))}$times · $usual';
}

/// „Warum mehr als sonst?“: je Kategorie, die mehr kostet als im Schnitt der
/// Monate davor, die Empfänger mit dem größten Mehr. Der Server schickt nur
/// Kategorien mit mindestens 30 € mehr; ohne solche bleibt der Abschnitt leer.
class WhyMoreSection extends StatelessWidget {
  const WhyMoreSection({required this.review, super.key});

  final dynamic review;

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final data = review is Map ? review as Map : const {};
    final items = _maps(data['why']);
    if (items.isEmpty) return const SizedBox.shrink();
    final running = data['complete'] == false;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const SizedBox(height: 22),
        const SectionTitle('Warum mehr als sonst?'),
        const SizedBox(height: 4),
        Text(
          running
              ? 'Schon jetzt mehr als sonst im ganzen Monat.'
              : 'Verglichen mit dem Schnitt der Monate davor.',
          style: textTheme.bodySmall,
        ),
        for (final item in items) ...[
          const SizedBox(height: 12),
          Text(
            '${item['name'] ?? 'Ohne Kategorie'}: '
            '+${_euro(_int(item['change_cents']))}',
            style: textTheme.titleMedium,
          ),
          const SizedBox(height: 2),
          Text(
            '${_euro(_int(item['cents']))} statt sonst '
            '${_euro(_int(item['usual_cents']))}',
            style: textTheme.bodySmall,
          ),
          for (final reason in _maps(item['reasons']))
            Padding(
              padding: const EdgeInsets.only(top: 4, left: 10),
              child: Text(
                '• ${whyReasonText(reason)}',
                style: textTheme.bodyMedium,
              ),
            ),
        ],
      ],
    );
  }
}
