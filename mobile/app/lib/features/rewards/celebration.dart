import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/networking/mobile_connection_controller.dart';
import '../../core/networking/rewards.dart';
import 'confetti.dart';

/// Symbol und Farbe zu etwas Verdientem.
({IconData icon, Color color}) rewardLook(Reward reward) =>
    switch (reward.kind) {
      'month' => (
        icon: Icons.workspace_premium_rounded,
        color: medalColor(reward.level),
      ),
      'goal' => (icon: Icons.savings_rounded, color: const Color(0xFF3CC98E)),
      'challenge' => (
        icon: Icons.local_fire_department_rounded,
        color: const Color(0xFFFF8A3D),
      ),
      _ => (icon: Icons.emoji_events_rounded, color: medalColor('gold')),
    };

Color medalColor(String? level) => switch (level) {
  'gold' => const Color(0xFFE5A50A),
  'silver' => const Color(0xFF8E9BAA),
  'bronze' => const Color(0xFFB8733B),
  _ => const Color(0xFF8A94A0),
};

/// Zeigt Verdientes genau einmal, sobald die Seite darunter frei ist. Ein offenes
/// Formular oder eine andere Seite geht vor; der Glückwunsch wartet so lange.
class RewardsGate extends StatefulWidget {
  const RewardsGate({required this.controller, required this.child, super.key});

  final MobileConnectionController controller;
  final Widget child;

  @override
  State<RewardsGate> createState() => _RewardsGateState();
}

class _RewardsGateState extends State<RewardsGate> {
  bool _showing = false;

  Future<void> _celebrate() async {
    final controller = widget.controller;
    final fresh = controller.rewards?.fresh ?? const <Reward>[];
    if (_showing || fresh.isEmpty || !mounted) return;
    if (ModalRoute.of(context)?.isCurrent != true) return;
    _showing = true;
    await showCelebration(context, fresh);
    _showing = false;
    await controller.celebrated(fresh);
  }

  @override
  Widget build(BuildContext context) {
    final current = ModalRoute.of(context)?.isCurrent ?? false;
    return AnimatedBuilder(
      animation: widget.controller,
      builder: (context, child) {
        final waiting = widget.controller.rewards?.fresh.isNotEmpty ?? false;
        if (waiting && current && !_showing) {
          WidgetsBinding.instance.addPostFrameCallback((_) => _celebrate());
        }
        return child!;
      },
      child: widget.child,
    );
  }
}

Future<void> showCelebration(BuildContext context, List<Reward> rewards) {
  HapticFeedback.mediumImpact();
  return showDialog<void>(
    context: context,
    builder: (_) => CelebrationDialog(rewards: rewards),
  );
}

class CelebrationDialog extends StatelessWidget {
  const CelebrationDialog({required this.rewards, super.key});

  final List<Reward> rewards;

  /// Das Wichtigste zuerst; der Rest steht klein darunter.
  static const _order = ['goal', 'month', 'challenge', 'badge'];

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final sorted = [
      for (final kind in _order)
        for (final reward in rewards)
          if (reward.kind == kind) reward,
    ];
    if (sorted.isEmpty) return const SizedBox.shrink();
    final first = sorted.first;
    final rest = sorted.skip(1).toList();
    final look = rewardLook(first);
    final headline = switch (first.kind) {
      'goal' => 'Geschafft!',
      'month' => switch (first.level) {
        'gold' => 'Gold für dich!',
        'silver' => 'Silber für dich!',
        _ => 'Bronze für dich!',
      },
      'challenge' => 'Stark!',
      _ => 'Neues Abzeichen',
    };
    return Stack(
      children: [
        AlertDialog(
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                _Pop(child: Icon(look.icon, size: 88, color: look.color)),
                const SizedBox(height: 12),
                Text(
                  headline,
                  style: textTheme.headlineSmall,
                  textAlign: TextAlign.center,
                ),
                const SizedBox(height: 8),
                Text(
                  first.title,
                  style: textTheme.titleMedium,
                  textAlign: TextAlign.center,
                ),
                if (first.detail.isNotEmpty)
                  Text(
                    first.detail,
                    style: textTheme.bodyMedium,
                    textAlign: TextAlign.center,
                  ),
                if (rest.isNotEmpty) ...[
                  const SizedBox(height: 18),
                  Text('Außerdem', style: textTheme.labelMedium),
                  for (final reward in rest)
                    Padding(
                      padding: const EdgeInsets.only(top: 8),
                      child: Row(
                        children: [
                          Icon(
                            rewardLook(reward).icon,
                            size: 22,
                            color: rewardLook(reward).color,
                          ),
                          const SizedBox(width: 10),
                          Expanded(child: Text(reward.title)),
                        ],
                      ),
                    ),
                ],
              ],
            ),
          ),
          actionsAlignment: MainAxisAlignment.center,
          actions: [
            FilledButton(
              onPressed: () => Navigator.of(context).pop(),
              child: const Text('Super!'),
            ),
          ],
        ),
        const Positioned.fill(child: Confetti()),
      ],
    );
  }
}

/// Lässt das Symbol einmal aufspringen.
class _Pop extends StatelessWidget {
  const _Pop({required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context) {
    if (MediaQuery.disableAnimationsOf(context)) return child;
    return TweenAnimationBuilder<double>(
      tween: Tween(begin: 0.3, end: 1),
      duration: const Duration(milliseconds: 600),
      curve: Curves.elasticOut,
      builder: (_, scale, child) => Transform.scale(scale: scale, child: child),
      child: child,
    );
  }
}
