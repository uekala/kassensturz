import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/notifications/phone_notices.dart';
import '../../core/privacy.dart';
import '../../core/widgets/klar_widgets.dart';

/// Schaltet die Mitteilungen dieses Handys ein oder aus: erst die Erlaubnis von
/// Android, dann der Schlüssel vom Server. Was schiefgeht, steht unten auf der Seite.
Future<void> switchNotices(
  BuildContext context,
  MobileConnectionController controller,
  PhoneNotices notices, {
  required bool on,
}) async {
  final session = controller.session;
  if (session == null) return;
  final messenger = ScaffoldMessenger.of(context);
  if (on && !await notices.askPermission()) {
    messenger.showSnackBar(
      SnackBar(
        content: const Text(
          'Android erlaubt Kassensturz keine Benachrichtigungen.',
        ),
        action: SnackBarAction(
          label: 'Einstellungen',
          onPressed: notices.openSettings,
        ),
      ),
    );
    return;
  }
  final answer = await controller.request(
    'PUT',
    '/api/v1/notices',
    body: {'enabled': on},
  );
  final data = answer.data;
  if (data == null) {
    messenger.showSnackBar(
      SnackBar(content: Text(answer.error ?? 'Das hat nicht geklappt.')),
    );
    return;
  }
  if (!on) return notices.turnOff();
  await notices.turnOn(
    url: session.serverUrl,
    internal: session.internalUrl,
    token: data['token'] as String,
    after: data['after'] as int,
    private: PrivacyMode.hidden.value,
  );
}

/// Mitteilungen dieses Handys: an oder aus, und welche.
class NoticesPage extends StatefulWidget {
  const NoticesPage({
    required this.controller,
    required this.notices,
    super.key,
  });

  final MobileConnectionController controller;
  final PhoneNotices notices;

  @override
  State<NoticesPage> createState() => _NoticesPageState();
}

class _NoticesPageState extends State<NoticesPage> {
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    widget.notices.load();
  }

  Future<void> _switch(bool on) async {
    setState(() => _busy = true);
    await switchNotices(context, widget.controller, widget.notices, on: on);
    if (mounted) setState(() => _busy = false);
  }

  Future<void> _choose(NoticeState state, NoticeKind kind, bool wanted) {
    final kinds = {...state.kinds};
    wanted ? kinds.add(kind) : kinds.remove(kind);
    return widget.notices.setKinds(kinds);
  }

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    return Scaffold(
      appBar: AppBar(title: const Text('Benachrichtigungen')),
      body: ValueListenableBuilder<NoticeState?>(
        valueListenable: widget.notices.state,
        builder: (context, state, _) {
          final on = state?.on ?? false;
          return ListView(
            padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
            children: [
              SwitchListTile(
                contentPadding: EdgeInsets.zero,
                title: const Text('Kassensturz darf sich melden'),
                subtitle: const Text(
                  'Auch wenn die App zu ist, ohne Google oder Home Assistant',
                ),
                value: on,
                onChanged: _busy ? null : _switch,
              ),
              if (state != null && on) ...[
                const SizedBox(height: 18),
                const SectionTitle('Worüber'),
                for (final kind in NoticeKind.values)
                  SwitchListTile(
                    contentPadding: EdgeInsets.zero,
                    title: Text(kind.label),
                    subtitle: Text(kind.detail),
                    value: state.kinds.contains(kind),
                    onChanged: (wanted) => _choose(state, kind, wanted),
                  ),
                const SizedBox(height: 12),
                Text(
                  'Die App sieht etwa alle 15 Minuten bei deinem Server nach, '
                  'bei ruhendem Handy seltener. Unterwegs muss er erreichbar '
                  'sein, zum Beispiel über Tailscale.',
                  style: textTheme.bodySmall,
                ),
              ],
            ],
          );
        },
      ),
    );
  }
}

/// Weist auf der Übersicht ein einziges Mal auf die Mitteilungen hin.
class NoticesOffer extends StatefulWidget {
  const NoticesOffer({
    required this.controller,
    required this.notices,
    super.key,
  });

  final MobileConnectionController controller;
  final PhoneNotices notices;

  @override
  State<NoticesOffer> createState() => _NoticesOfferState();
}

class _NoticesOfferState extends State<NoticesOffer> {
  bool _busy = false;

  Future<void> _turnOn() async {
    setState(() => _busy = true);
    await switchNotices(context, widget.controller, widget.notices, on: true);
    if (mounted) setState(() => _busy = false);
  }

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    return ValueListenableBuilder<bool>(
      valueListenable: widget.notices.offer,
      builder: (context, offer, _) {
        if (!offer || !widget.controller.canUseNotices) {
          return const SizedBox.shrink();
        }
        return Container(
          margin: const EdgeInsets.only(top: 18),
          padding: const EdgeInsets.fromLTRB(16, 14, 8, 8),
          decoration: BoxDecoration(
            color: klar.surface,
            borderRadius: BorderRadius.circular(16),
            border: Border.all(color: klar.border, width: 1.5),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text('Soll ich mich melden?', style: textTheme.titleMedium),
              const SizedBox(height: 4),
              Padding(
                padding: const EdgeInsets.only(right: 8),
                child: Text(
                  'Bei neuen Buchungen, Fristen und wenn ein Konto knapp wird, '
                  'direkt von dieser App.',
                  style: textTheme.bodyMedium,
                ),
              ),
              const SizedBox(height: 4),
              OverflowBar(
                alignment: MainAxisAlignment.end,
                children: [
                  TextButton(
                    onPressed: _busy ? null : widget.notices.closeOffer,
                    child: const Text('Nein danke'),
                  ),
                  TextButton(
                    onPressed: _busy ? null : _turnOn,
                    child: const Text('Einschalten'),
                  ),
                ],
              ),
            ],
          ),
        );
      },
    );
  }
}
