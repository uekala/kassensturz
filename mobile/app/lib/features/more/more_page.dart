import 'package:material_ui/material_ui.dart';

import '../../core/design/app_appearance.dart';
import '../../core/design/app_theme.dart';
import '../../core/widgets/klar_widgets.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/networking/mobile_pairing_payload.dart';
import '../../core/notifications/phone_notices.dart';
import '../../core/privacy.dart';
import '../../core/security/app_lock.dart';
import '../../core/update/update_check.dart';
import '../rewards/rewards_page.dart';
import 'admin_page.dart';
import 'categories_page.dart';
import 'pairing_scanner_page.dart';

class MorePage extends StatefulWidget {
  const MorePage({
    required this.controller,
    this.updates,
    this.appLock,
    this.notices,
    super.key,
  });

  /// Fingerabdrucksperre der App; ohne sie ist der Schalter ausgeblendet.
  final AppLock? appLock;

  final MobileConnectionController controller;

  /// Mitteilungen des Handys; ohne sie ist der Schalter ausgeblendet.
  final PhoneNotices? notices;

  /// Vorhanden in Release-Builds auf Android; zeigt den Update-Schalter.
  final UpdateChecker? updates;

  @override
  State<MorePage> createState() => _MorePageState();
}

class _MorePageState extends State<MorePage> {
  final _formKey = GlobalKey<FormState>();
  late final TextEditingController _server;

  /// Interne Adresse aus dem gescannten Kopplungscode.
  String? _scannedInternal;
  late final TextEditingController _secret;
  late final TextEditingController _device;
  bool _updateCheck = true;
  bool _lockEnabled = false;
  bool _lockSupported = false;
  bool _noticesOn = false;
  bool _noticesBusy = false;

  Future<void> _loadLock() async {
    final lock = widget.appLock;
    if (lock == null) return;
    final supported = await lock.supported;
    final enabled = supported && await lock.enabled;
    if (!mounted) return;
    setState(() {
      _lockSupported = supported;
      _lockEnabled = enabled;
    });
  }

  Future<void> _loadNotices() async {
    final on = await widget.notices?.isOn ?? false;
    if (mounted) setState(() => _noticesOn = on);
  }

  Future<void> _setNotices(bool value) async {
    final notices = widget.notices;
    final session = widget.controller.session;
    if (notices == null || session == null || _noticesBusy) return;
    final messenger = ScaffoldMessenger.of(context);
    setState(() => _noticesBusy = true);
    try {
      if (value && !await notices.askPermission()) {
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
      final answer = await widget.controller.request(
        'PUT',
        '/api/v1/notices',
        body: {'enabled': value},
      );
      final data = answer.data;
      if (data == null) {
        messenger.showSnackBar(
          SnackBar(content: Text(answer.error ?? 'Das hat nicht geklappt.')),
        );
        return;
      }
      if (value) {
        await notices.turnOn(
          url: session.serverUrl,
          internal: session.internalUrl,
          token: data['token'] as String,
          after: data['after'] as int,
          private: PrivacyMode.hidden.value,
        );
      } else {
        await notices.turnOff();
      }
      await _loadNotices();
    } finally {
      if (mounted) setState(() => _noticesBusy = false);
    }
  }

  /// Das Ein- und Ausschalten der Sperre braucht den Fingerabdruck, damit sie niemand
  /// anderes auf einem entsperrten Handy ändern kann.
  Future<void> _setLock(bool value) async {
    final lock = widget.appLock;
    if (lock == null) return;
    final messenger = ScaffoldMessenger.of(context);
    final confirmed = await lock.unlock(
      value ? 'App-Sperre einschalten' : 'App-Sperre ausschalten',
    );
    if (!confirmed) {
      messenger.showSnackBar(
        const SnackBar(content: Text('Nicht bestätigt, nichts geändert.')),
      );
      return;
    }
    await lock.setEnabled(value);
    if (mounted) setState(() => _lockEnabled = value);
  }

  @override
  void initState() {
    super.initState();
    _loadLock();
    _loadNotices();
    final updates = widget.updates;
    if (updates != null && updates.supported) {
      updates.enabled.then((value) {
        if (mounted) setState(() => _updateCheck = value);
      }, onError: (_) {});
    }
    _server = TextEditingController();
    _secret = TextEditingController();
    _device = TextEditingController(text: 'Dieses Gerät');
  }

  @override
  void dispose() {
    _server.dispose();
    _secret.dispose();
    _device.dispose();
    super.dispose();
  }

  Future<void> _checkServer() async {
    await widget.controller.checkServer(_server.text);
  }

  Future<void> _scanPairingCode() async {
    final rawValue = await Navigator.of(context).push<String>(
      MaterialPageRoute(builder: (_) => const PairingScannerPage()),
    );
    if (!mounted || rawValue == null) return;

    try {
      final payload = MobilePairingPayload.fromRawValue(rawValue);
      _server.text = payload.serverUrl;
      _secret.text = payload.pairingSecret;
      _scannedInternal = payload.internalUrl;
      FocusScope.of(context).unfocus();
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text(
            'Pairing-Code gelesen. Prüfe die Serveradresse und kopple das Gerät.',
          ),
        ),
      );
    } on FormatException catch (error) {
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: Text(error.message.toString())));
    }
  }

  Future<void> _pair() async {
    if (!_formKey.currentState!.validate()) return;
    final result = await widget.controller.pair(
      serverUrl: _server.text,
      pairingSecret: _secret.text,
      deviceName: _device.text,
      internalUrl: _scannedInternal,
    );
    if (result && mounted) {
      _secret.clear();
      FocusScope.of(context).unfocus();
    }
  }

  Future<void> _editInternal() async {
    final controller = TextEditingController(
      text: widget.controller.session?.internalUrl ?? '',
    );
    final value = await showDialog<String>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('Interne Adresse'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text(
              'HTTPS-Adresse, unter der Kassensturz im Heimnetz erreichbar ist, '
              'z. B. über deinen Reverse-Proxy. Im WLAN nimmt die App diese, '
              'über mobile Daten die externe. Ist eine nicht erreichbar, '
              'wechselt sie von selbst. Leer lassen zum Entfernen.',
            ),
            const SizedBox(height: 12),
            TextField(
              controller: controller,
              keyboardType: TextInputType.url,
              autocorrect: false,
              decoration: const InputDecoration(labelText: 'https://…'),
            ),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(dialogContext),
            child: const Text('Abbrechen'),
          ),
          TextButton(
            onPressed: () => Navigator.pop(dialogContext, controller.text),
            child: const Text('Speichern'),
          ),
        ],
      ),
    );
    controller.dispose();
    if (value == null || !mounted) return;
    if (await widget.controller.setInternalUrl(value)) {
      await widget.notices?.setInternal(widget.controller.session?.internalUrl);
    }
  }

  Future<void> _disconnect() async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('Verbindung trennen?'),
        content: const Text(
          'Dieses Gerät wird am Server abgemeldet. Deine Daten bleiben auf '
          'dem Server. Zum erneuten Verbinden brauchst du einen neuen '
          'QR-Code aus Kassensturz.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(dialogContext).pop(false),
            child: const Text('Abbrechen'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(dialogContext).pop(true),
            child: const Text('Trennen'),
          ),
        ],
      ),
    );
    if (confirmed != true) return;
    await widget.controller.logout();
    // Mit der Anmeldung endet am Server auch der Schlüssel für Mitteilungen.
    await widget.notices?.turnOff();
    await _loadNotices();
  }

  static String _formatSync(DateTime? value) {
    if (value == null) return 'Noch nicht synchronisiert';
    final local = value.toLocal();
    final day = local.day.toString().padLeft(2, '0');
    final month = local.month.toString().padLeft(2, '0');
    final hour = local.hour.toString().padLeft(2, '0');
    final minute = local.minute.toString().padLeft(2, '0');
    return '$day.$month.${local.year}, $hour:$minute Uhr';
  }

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    final textTheme = Theme.of(context).textTheme;
    return AnimatedBuilder(
      animation: widget.controller,
      builder: (context, _) {
        final state = widget.controller;
        final session = state.session;
        final connected = state.isConnected;
        return ListView(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 24),
          children: [
            _StatusCard(
              loading: state.isLoading,
              busy: state.isBusy,
              connected: connected,
              unreachable: state.linkState == ServerLinkState.unreachable,
              serverUrl: session?.serverUrl,
              deviceName: session?.deviceName,
              error: state.errorMessage,
              status: state.statusMessage,
              onCheck: connected && !state.isBusy
                  ? state.checkConnection
                  : null,
              onLogout: connected && !state.isBusy ? _disconnect : null,
            ),
            if (!connected) ...[
              const SizedBox(height: 22),
              _sectionTitle(context, 'MIT DEINEM SERVER VERBINDEN'),
              const SizedBox(height: 8),
              Container(
                padding: const EdgeInsets.all(17),
                decoration: _cardDecoration(KlarColors.of(context)),
                child: Form(
                  key: _formKey,
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      _fieldLabel('Serveradresse'),
                      TextFormField(
                        controller: _server,
                        keyboardType: TextInputType.url,
                        textInputAction: TextInputAction.next,
                        autocorrect: false,
                        enableSuggestions: false,
                        decoration: const InputDecoration(
                          hintText: 'https://dein-server.ts.net',
                          border: OutlineInputBorder(),
                          isDense: true,
                        ),
                        validator: (value) {
                          final uri = Uri.tryParse((value ?? '').trim());
                          if (uri == null ||
                              uri.scheme != 'https' ||
                              uri.host.isEmpty ||
                              uri.userInfo.isNotEmpty ||
                              uri.hasQuery ||
                              uri.hasFragment ||
                              (uri.path.isNotEmpty && uri.path != '/')) {
                            return 'Bitte eine gültige HTTPS-Adresse eingeben.';
                          }
                          return null;
                        },
                      ),
                      Align(
                        alignment: Alignment.centerLeft,
                        child: OutlinedButton.icon(
                          onPressed: state.isBusy ? null : _checkServer,
                          icon: const Icon(Icons.wifi_tethering_rounded),
                          label: const Text('Server prüfen'),
                        ),
                      ),
                      const SizedBox(height: 14),
                      Align(
                        alignment: Alignment.centerLeft,
                        child: OutlinedButton.icon(
                          onPressed: state.isBusy ? null : _scanPairingCode,
                          icon: const Icon(Icons.qr_code_scanner_rounded),
                          label: const Text('QR-Code scannen'),
                        ),
                      ),
                      const SizedBox(height: 6),
                      _fieldLabel('Einmaliger Pairing-Code'),
                      TextFormField(
                        controller: _secret,
                        textInputAction: TextInputAction.next,
                        autocorrect: false,
                        enableSuggestions: false,
                        decoration: const InputDecoration(
                          hintText: 'Code aus Kassensturz einfügen',
                          border: OutlineInputBorder(),
                          isDense: true,
                        ),
                        validator: (value) {
                          final length = (value ?? '').trim().length;
                          return length >= 43 && length <= 128
                              ? null
                              : 'Der Pairing-Code ist ungültig.';
                        },
                      ),
                      const SizedBox(height: 14),
                      _fieldLabel('Gerätename'),
                      TextFormField(
                        controller: _device,
                        textInputAction: TextInputAction.done,
                        decoration: const InputDecoration(
                          border: OutlineInputBorder(),
                          isDense: true,
                        ),
                        validator: (value) {
                          final name = (value ?? '').trim();
                          return name.isNotEmpty && name.length <= 64
                              ? null
                              : 'Bitte maximal 64 Zeichen eingeben.';
                        },
                        onFieldSubmitted: (_) {
                          if (!state.isBusy) _pair();
                        },
                      ),
                      const SizedBox(height: 16),
                      FilledButton.icon(
                        onPressed: state.isBusy ? null : _pair,
                        icon: const Icon(Icons.link_rounded),
                        label: const Text('Gerät sicher koppeln'),
                      ),
                      const SizedBox(height: 10),
                      Text(
                        'Den Einmal-Code erzeugst du in Kassensturz unter Einstellungen → Mobile Geräte. Er ist fünf Minuten gültig und kann nur einmal verwendet werden.',
                        style: TextStyle(
                          fontSize: 12,
                          height: 1.45,
                          color: colors.onSurfaceVariant,
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ] else ...[
              if (state.serverNeedsUpdate) ...[
                const SizedBox(height: 10),
                const _InfoTile(
                  icon: Icons.system_update_alt_rounded,
                  title: 'Server aktualisieren',
                  subtitle:
                      'Dieser Server kann noch keine Umsätze speichern. '
                      'Aktualisiere den Kassensturz-Server.',
                ),
              ],
              const SizedBox(height: 18),
              // Adresse und Gerät stehen schon in der Karte darüber.
              TileGrid(
                children: [
                  KlarTile(
                    icon: Icons.home_outlined,
                    title: 'Heimnetz-Adresse',
                    subtitle: session?.internalUrl == null
                        ? 'Nicht eingetragen – tippen zum Eintragen'
                        : state.activeAddressLabel.isNotEmpty
                        ? 'Aktiv: ${state.activeAddressLabel}'
                        : session!.internalUrl!,
                    onTap: state.isBusy ? null : _editInternal,
                  ),
                  KlarTile(
                    icon: Icons.sync_rounded,
                    title: 'Synchronisiert',
                    subtitle: _formatSync(state.lastSyncAt),
                  ),
                  if (widget.controller.canManage)
                    KlarTile(
                      icon: Icons.category_outlined,
                      title: 'Kategorien',
                      subtitle: widget.controller.canManageRules
                          ? 'Kategorien, Regeln, Gelerntes'
                          : 'Kategorien und Gelerntes',
                      onTap: () => Navigator.of(context).push<void>(
                        MaterialPageRoute(
                          builder: (_) =>
                              CategoriesPage(controller: widget.controller),
                        ),
                      ),
                    ),
                  if (widget.controller.canShowRewards)
                    KlarTile(
                      icon: Icons.emoji_events_outlined,
                      title: 'Erfolge',
                      subtitle: widget.controller.rewards?.enabled == false
                          ? 'Ausgeschaltet'
                          : 'Medaillen, Abzeichen, Challenge',
                      onTap: () => Navigator.of(context).push<void>(
                        MaterialPageRoute(
                          builder: (_) =>
                              RewardsPage(controller: widget.controller),
                        ),
                      ),
                    ),
                  if (widget.controller.canAdminister)
                    KlarTile(
                      icon: Icons.tune_rounded,
                      title: 'Verwaltung',
                      subtitle: 'Personen, Kalender, Geräte, Daten',
                      onTap: () => Navigator.of(context).push<void>(
                        MaterialPageRoute(
                          builder: (_) =>
                              AdminPage(controller: widget.controller),
                        ),
                      ),
                    ),
                  const KlarTile(
                    icon: Icons.privacy_tip_outlined,
                    title: 'Datenschutz',
                    subtitle: 'Alles bleibt auf deinem Server',
                  ),
                ],
              ),
            ],
            const SizedBox(height: 22),
            _sectionTitle(context, 'APP'),
            const SizedBox(height: 10),
            ValueListenableBuilder<Appearance>(
              valueListenable: AppAppearance.preferences,
              builder: (context, appearance, _) => OutlinedPanel(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('Aussehen', style: textTheme.titleMedium),
                    const SizedBox(height: 10),
                    DropdownButtonFormField<ThemeMode>(
                      initialValue: appearance.mode,
                      decoration: const InputDecoration(
                        labelText: 'Darstellung',
                      ),
                      items: const [
                        DropdownMenuItem(
                          value: ThemeMode.system,
                          child: Text('System'),
                        ),
                        DropdownMenuItem(
                          value: ThemeMode.light,
                          child: Text('Hell'),
                        ),
                        DropdownMenuItem(
                          value: ThemeMode.dark,
                          child: Text('Dunkel'),
                        ),
                      ],
                      onChanged: (mode) => AppAppearance.set(mode: mode),
                    ),
                    const SizedBox(height: 10),
                    DropdownButtonFormField<AppAccent>(
                      initialValue: appearance.accent,
                      decoration: const InputDecoration(
                        labelText: 'Akzentfarbe',
                      ),
                      items: [
                        for (final accent in AppAccent.values)
                          DropdownMenuItem(
                            value: accent,
                            child: Text(accent.label),
                          ),
                      ],
                      onChanged: (accent) => AppAppearance.set(accent: accent),
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 10),
            ValueListenableBuilder<bool>(
              valueListenable: PrivacyMode.hidden,
              builder: (context, hidden, _) => TileGrid(
                children: [
                  _SwitchTile(
                    icon: Icons.visibility_off_outlined,
                    title: 'Privatmodus',
                    subtitle: 'Beträge als „••• €“, auch über das Auge oben',
                    value: hidden,
                    onChanged: PrivacyMode.set,
                  ),
                  if ((widget.notices?.supported ?? false) &&
                      state.canUseNotices)
                    _SwitchTile(
                      icon: Icons.notifications_outlined,
                      title: 'Benachrichtigungen',
                      subtitle: _noticesOn
                          ? 'Kommen von dieser App statt aus Home Assistant'
                          : 'Neue Buchungen und Hinweise direkt aufs Handy',
                      value: _noticesOn,
                      onChanged: _noticesBusy ? null : _setNotices,
                    ),
                  if (widget.appLock != null)
                    _SwitchTile(
                      icon: Icons.fingerprint_rounded,
                      title: 'App-Sperre',
                      subtitle: _lockSupported
                          ? 'Fingerabdruck, Gesicht oder PIN beim Öffnen'
                          : 'Erst eine Displaysperre am Handy einrichten',
                      value: _lockEnabled,
                      onChanged: _lockSupported ? _setLock : null,
                    ),
                  if (widget.updates?.supported ?? false)
                    _SwitchTile(
                      icon: Icons.system_update_outlined,
                      title: 'App-Updates',
                      subtitle:
                          'Beim Start suchen · '
                          'installiert ${widget.updates!.currentVersion}',
                      value: _updateCheck,
                      onChanged: (value) {
                        setState(() => _updateCheck = value);
                        widget.updates!.setEnabled(value);
                      },
                    ),
                ],
              ),
            ),
            const SizedBox(height: 22),
            Center(
              child: Text(
                'Kassensturz Mobile · lokale Verbindung',
                style: textTheme.labelSmall?.copyWith(
                  color: colors.onSurfaceVariant,
                ),
              ),
            ),
          ],
        );
      },
    );
  }

  static Widget _sectionTitle(BuildContext context, String title) {
    return Text(
      title,
      style: Theme.of(context).textTheme.labelSmall?.copyWith(
        color: Theme.of(context).colorScheme.onSurfaceVariant,
        fontWeight: FontWeight.w800,
        letterSpacing: 1,
      ),
    );
  }

  static Widget _fieldLabel(String value) => Padding(
    padding: const EdgeInsets.only(bottom: 6),
    child: Text(
      value,
      style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700),
    ),
  );

  static BoxDecoration _cardDecoration(KlarColors klar) => BoxDecoration(
    color: klar.surface,
    borderRadius: BorderRadius.circular(20),
    border: Border.all(color: klar.ink, width: 1.5),
  );
}

class _StatusCard extends StatelessWidget {
  const _StatusCard({
    required this.loading,
    required this.busy,
    required this.connected,
    required this.unreachable,
    required this.serverUrl,
    required this.deviceName,
    required this.error,
    required this.status,
    required this.onCheck,
    required this.onLogout,
  });

  final bool loading;
  final bool busy;
  final bool connected;
  final bool unreachable;
  final String? serverUrl;
  final String? deviceName;
  final String? error;
  final String? status;
  final Future<bool> Function()? onCheck;
  final Future<void> Function()? onLogout;

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final colors = Theme.of(context).colorScheme;
    final online = connected && !unreachable;
    final background = online ? klar.softBrand : klar.softWarn;
    final foreground = online ? klar.brand : klar.warn;
    return Container(
      padding: const EdgeInsets.all(17),
      decoration: BoxDecoration(
        color: klar.surface,
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: klar.ink, width: 1.5),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              CircleAvatar(
                backgroundColor: background,
                child: Icon(
                  online ? Icons.cloud_done_outlined : Icons.cloud_off_outlined,
                  color: foreground,
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      loading
                          ? 'Sitzung wird geladen'
                          : online
                          ? 'Mit Kassensturz verbunden'
                          : connected
                          ? 'Server nicht erreichbar'
                          : 'Noch nicht verbunden',
                      style: const TextStyle(fontWeight: FontWeight.w800),
                    ),
                    const SizedBox(height: 3),
                    Text(
                      connected
                          ? (deviceName ?? 'Dieses Gerät')
                          : 'Dein eigener Kassensturz-Server',
                      style: TextStyle(fontSize: 12, color: klar.mutedInk),
                    ),
                  ],
                ),
              ),
              Text(
                online
                    ? 'VERBUNDEN'
                    : connected
                    ? 'NICHT ERREICHBAR'
                    : 'OFFLINE',
                style: TextStyle(
                  color: foreground,
                  fontSize: 12,
                  fontWeight: FontWeight.w800,
                  letterSpacing: 0.5,
                ),
              ),
            ],
          ),
          if (serverUrl != null) ...[
            const SizedBox(height: 10),
            SelectableText(
              serverUrl!,
              style: TextStyle(fontSize: 12, color: klar.mutedInk),
            ),
          ],
          if (error != null) ...[
            const SizedBox(height: 10),
            Text(error!, style: TextStyle(color: colors.error, fontSize: 12)),
          ],
          if (status != null) ...[
            const SizedBox(height: 10),
            Text(
              status!,
              style: TextStyle(color: colors.primary, fontSize: 12),
            ),
          ],
          if (connected) ...[
            const SizedBox(height: 12),
            Wrap(
              spacing: 8,
              children: [
                OutlinedButton.icon(
                  onPressed: busy ? null : onCheck,
                  icon: const Icon(Icons.refresh_rounded),
                  label: const Text('Verbindung testen'),
                ),
                TextButton.icon(
                  onPressed: busy ? null : onLogout,
                  style: TextButton.styleFrom(foregroundColor: klar.warn),
                  icon: const Icon(Icons.link_off_rounded),
                  label: const Text('Trennen'),
                ),
              ],
            ),
          ],
          if (busy) ...[
            const SizedBox(height: 10),
            const LinearProgressIndicator(),
          ],
        ],
      ),
    );
  }
}

class _InfoTile extends StatelessWidget {
  const _InfoTile({
    required this.icon,
    required this.title,
    required this.subtitle,
  });

  final IconData icon;
  final String title;
  final String subtitle;

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final colors = Theme.of(context).colorScheme;
    return Padding(
      padding: const EdgeInsets.only(bottom: 7),
      child: Material(
        color: klar.surface,
        borderRadius: BorderRadius.circular(14),
        clipBehavior: Clip.antiAlias,
        child: ListTile(
          dense: true,
          leading: Icon(icon, color: colors.primary),
          title: Text(
            title,
            style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w700),
          ),
          subtitle: Text(subtitle, style: const TextStyle(fontSize: 12)),
        ),
      ),
    );
  }
}

/// Eine Kachel mit Schalter; ein Tipp irgendwo auf die Kachel schaltet um.
class _SwitchTile extends StatelessWidget {
  const _SwitchTile({
    required this.icon,
    required this.title,
    required this.subtitle,
    required this.value,
    required this.onChanged,
  });

  final IconData icon;
  final String title;
  final String subtitle;
  final bool value;
  final ValueChanged<bool>? onChanged;

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    final change = onChanged;
    return Semantics(
      toggled: value,
      child: Material(
        color: klar.surface,
        clipBehavior: Clip.antiAlias,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(18),
          side: BorderSide(color: value ? klar.brand : klar.border, width: 1.5),
        ),
        child: InkWell(
          onTap: change == null ? null : () => change(!value),
          child: Padding(
            padding: const EdgeInsets.fromLTRB(14, 10, 8, 13),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Icon(icon, color: klar.brand),
                    const Spacer(),
                    Switch(value: value, onChanged: change),
                  ],
                ),
                const SizedBox(height: 4),
                Text(
                  title,
                  style: textTheme.titleSmall?.copyWith(
                    fontWeight: FontWeight.w700,
                  ),
                ),
                const SizedBox(height: 2),
                Text(
                  subtitle,
                  maxLines: 3,
                  overflow: TextOverflow.ellipsis,
                  style: textTheme.bodySmall,
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
