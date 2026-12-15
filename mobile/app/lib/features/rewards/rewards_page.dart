import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/networking/rewards.dart';
import '../../core/widgets/klar_widgets.dart';
import 'celebration.dart';
import 'challenge_card.dart';
import 'challenge_sheet.dart';

/// Wochen-Challenge, Monatsmedaillen und Abzeichen, mit dem Schalter dafür.
class RewardsPage extends StatefulWidget {
  const RewardsPage({required this.controller, super.key});

  final MobileConnectionController controller;

  @override
  State<RewardsPage> createState() => _RewardsPageState();
}

class _RewardsPageState extends State<RewardsPage> {
  bool _busy = false;

  Future<void> _send(
    String method,
    String path, {
    Map<String, dynamic>? body,
  }) async {
    setState(() => _busy = true);
    final messenger = ScaffoldMessenger.maybeOf(context);
    final result = await widget.controller.request(
      method,
      path,
      body: body,
      reload: true,
    );
    if (mounted) setState(() => _busy = false);
    if (result.error == null) return;
    messenger
      ?..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(result.error!)));
  }

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    return Scaffold(
      appBar: AppBar(title: const Text('Erfolge')),
      body: AnimatedBuilder(
        animation: widget.controller,
        builder: (context, _) {
          final rewards = widget.controller.rewards;
          if (rewards == null) {
            return const Padding(
              padding: EdgeInsets.symmetric(horizontal: 20),
              child: QuietMessage('Das ließ sich nicht laden.'),
            );
          }
          final challenge = rewards.challenge;
          return ListView(
            padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
            children: [
              if (rewards.enabled) ...[
                const SectionTitle('Wochen-Challenge'),
                const SizedBox(height: 10),
                if (challenge != null)
                  ChallengeCard(
                    challenge: challenge,
                    onStop: _busy
                        ? null
                        : () => _send('DELETE', '/api/v1/rewards/challenge'),
                  )
                else ...[
                  Text(
                    'Setz dir für sieben Tage ein Limit, zum Beispiel für '
                    'Lieferdienste. Freiwillig und nur für dich.',
                    style: textTheme.bodyMedium,
                  ),
                  const SizedBox(height: 10),
                  OutlinedButton.icon(
                    onPressed: () => showChallengeSheet(
                      context,
                      controller: widget.controller,
                    ),
                    icon: const Icon(
                      Icons.local_fire_department_rounded,
                      size: 18,
                    ),
                    label: const Text('Challenge starten'),
                  ),
                ],
                const SizedBox(height: 26),
                const SectionTitle('Medaillen'),
                const SizedBox(height: 4),
                if (rewards.months.isEmpty)
                  const QuietMessage(
                    'Am Monatsanfang gibt es eine Medaille für den letzten '
                    'Monat: Gold für alle Budgets gehalten, Silber ab drei '
                    'Vierteln, Bronze ab der Hälfte.',
                  )
                else
                  for (final month in rewards.months)
                    ListTile(
                      contentPadding: EdgeInsets.zero,
                      leading: Icon(
                        month.level == null
                            ? Icons.circle_outlined
                            : Icons.workspace_premium_rounded,
                        size: 32,
                        color: medalColor(month.level),
                      ),
                      title: Text(month.title),
                      subtitle: Text(month.detail),
                      trailing: month.level == null
                          ? null
                          : Text(_medalName(month.level)),
                    ),
                const SizedBox(height: 22),
                SectionTitle(
                  'Abzeichen (${rewards.earned} von ${rewards.badges.length})',
                ),
                const SizedBox(height: 4),
                for (final badge in rewards.badges) _BadgeRow(badge: badge),
                const SizedBox(height: 18),
              ],
              SwitchListTile(
                contentPadding: EdgeInsets.zero,
                title: const Text('Erfolge anzeigen'),
                subtitle: const Text(
                  'Medaillen, Abzeichen, Challenge und Konfetti. Verdientes '
                  'bleibt auch ausgeschaltet gespeichert.',
                ),
                value: rewards.enabled,
                onChanged: _busy
                    ? null
                    : (value) => _send(
                        'PUT',
                        '/api/v1/rewards',
                        body: {'enabled': value},
                      ),
              ),
            ],
          );
        },
      ),
    );
  }
}

String _medalName(String? level) => switch (level) {
  'gold' => 'Gold',
  'silver' => 'Silber',
  _ => 'Bronze',
};

class _BadgeRow extends StatelessWidget {
  const _BadgeRow({required this.badge});

  final RewardBadge badge;

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    return ListTile(
      contentPadding: EdgeInsets.zero,
      leading: Icon(
        badge.earned ? Icons.emoji_events_rounded : Icons.lock_outline_rounded,
        size: 28,
        color: badge.earned ? medalColor('gold') : klar.mutedInk,
      ),
      title: Text(
        badge.title,
        style: badge.earned ? null : TextStyle(color: klar.mutedInk),
      ),
      subtitle: Text(badge.hint),
      trailing: badge.earned
          ? Icon(
              Icons.check_rounded,
              color: klar.brand,
              semanticLabel: 'Verdient',
            )
          : null,
    );
  }
}
