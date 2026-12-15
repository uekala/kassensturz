import 'package:material_ui/material_ui.dart';

import '../../core/formatting.dart';
import '../../core/networking/rewards.dart';
import '../../core/widgets/klar_widgets.dart';

/// Die laufende Challenge: wie viel noch geht und wie lange.
class ChallengeCard extends StatelessWidget {
  const ChallengeCard({required this.challenge, this.onStop, super.key});

  final RewardChallenge challenge;

  /// Beendet sie vorzeitig; null blendet den Knopf aus.
  final VoidCallback? onStop;

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final left = challenge.limitCents - challenge.spentCents;
    final String state;
    if (challenge.daysLeft == 0) {
      state =
          'Die Woche ist um. Ergebnis am '
          '${formatShortDate(challenge.resultOn)}, falls noch etwas '
          'nachgebucht wird.';
    } else if (challenge.over) {
      state =
          'Über dem Limit. Kein Drama, nächste Woche gibt es eine neue '
          'Chance.';
    } else if (challenge.daysLeft == 1) {
      state = 'Noch ${formatEuro(left / 100)}, heute ist der letzte Tag.';
    } else {
      state =
          'Noch ${formatEuro(left / 100)} für '
          '${challenge.daysLeft} Tage.';
    }
    return OutlinedPanel(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('Wochen-Challenge', style: textTheme.labelMedium),
          const SizedBox(height: 4),
          Text(
            '${challenge.category}: höchstens '
            '${formatEuro(challenge.limitCents / 100)}',
            style: textTheme.titleMedium,
          ),
          const SizedBox(height: 10),
          ThickBar(
            value: challenge.limitCents <= 0
                ? 0
                : (challenge.spentCents / challenge.limitCents)
                      .clamp(0.0, 1.0)
                      .toDouble(),
            over: challenge.over,
          ),
          const SizedBox(height: 8),
          Text(state, style: textTheme.bodyMedium),
          if (onStop != null)
            Align(
              alignment: Alignment.centerLeft,
              child: TextButton(
                onPressed: onStop,
                child: const Text('Challenge beenden'),
              ),
            ),
        ],
      ),
    );
  }
}
