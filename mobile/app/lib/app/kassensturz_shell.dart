import 'dart:async';
import 'dart:io';

import 'package:material_ui/material_ui.dart';

import '../core/design/app_theme.dart';
import '../core/design/klar_tint.dart';
import '../core/networking/mobile_connection_controller.dart';
import '../core/notifications/phone_notices.dart';
import '../features/accounts/cash_account_dialog.dart';
import '../features/accounts/server_finance_pages.dart';
import '../features/accounts/statement_import.dart';
import '../features/analysis/analysis_page.dart';
import '../features/budget/planning_page.dart';
import '../features/budget/triage_page.dart';
import '../features/budget/wishes_page.dart';
import 'package:quick_actions/quick_actions.dart';
import 'package:url_launcher/url_launcher.dart';

import '../core/privacy.dart';
import '../core/share/shared_files.dart';
import '../core/security/app_lock.dart';
import '../core/update/update_check.dart';
import '../features/dashboard/live_dashboard_page.dart';
import '../features/more/connect_required_page.dart';
import '../features/more/contract_detail_page.dart';
import '../features/more/more_page.dart';
import '../features/more/papers_page.dart';
import '../features/rewards/celebration.dart';
import '../features/transactions/quick_entry_sheet.dart';
import '../features/transactions/receipt_scan_page.dart';
import '../features/transactions/receipts_section.dart';
import '../features/transactions/transaction_editor_page.dart';
import '../features/transactions/transactions_page.dart';

/// Die Kennungen der Kürzel am App-Symbol.
const shortcutExpense = 'ausgabe';
const shortcutStatement = 'kontoauszug';
const shortcutTransactions = 'umsaetze';
const shortcutReceipt = 'kassenbon';

class KassensturzShell extends StatefulWidget {
  const KassensturzShell({
    super.key,
    this.mobileConnectionController,
    this.updateChecker,
    this.appLock,
    this.phoneNotices,
    this.quickActions,
    this.sharedFiles,
    this.receiptPicker,
    this.statementPicker = pickStatementFile,
  });

  final AppLock? appLock;
  final PhoneNotices? phoneNotices;

  /// Woher ein Kontoauszug auf der Konten-Seite kommt; Tests geben ihre eigene Quelle.
  final StatementPicker statementPicker;

  final UpdateChecker? updateChecker;

  /// Kürzel am App-Symbol; Tests geben ihre eigenen.
  final QuickActions? quickActions;

  /// Woher das Foto eines Kassenbons kommt; Tests geben ihre eigene Quelle.
  final ReceiptPicker? receiptPicker;

  /// Dateien, die über „Teilen“ ankommen. Ohne Angabe die echte Quelle,
  /// außer in Widget-Tests, wo es das Android-Plugin nicht gibt.
  final SharedFileSource? sharedFiles;

  /// Die App zeigt nur Serverdaten. Ohne Verbindung bittet sie den Nutzer,
  /// sich zu verbinden; es gibt keine Beispiel- oder Gerätedaten.
  final MobileConnectionController? mobileConnectionController;

  @override
  State<KassensturzShell> createState() => _KassensturzShellState();
}

class _KassensturzShellState extends State<KassensturzShell>
    with WidgetsBindingObserver {
  int _selectedIndex = 0;
  late final MobileConnectionController _mobileConnectionController;
  late final UpdateChecker _updates = widget.updateChecker ?? UpdateChecker();
  late final PhoneNotices _notices = widget.phoneNotices ?? PhoneNotices();

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _mobileConnectionController =
        widget.mobileConnectionController ??
        MobileConnectionController.preview();
    _restored = _mobileConnectionController.restore();
    _checkForUpdate();
    _setUpShortcuts();
    _setUpSharing();
    unawaited(_notices.loadOffer());
    unawaited(_notices.listen(_openNotice));
  }

  StreamSubscription<List<String>>? _shared;

  /// Eine geteilte Datei (PDF oder CSV aus der Bank-App oder den Downloads)
  /// geht direkt in den Kontoauszug-Import, wie über die Dateiauswahl.
  Future<void> _setUpSharing() async {
    final source =
        widget.sharedFiles ??
        (Platform.isAndroid && !Platform.environment.containsKey('FLUTTER_TEST')
            ? PluginSharedFileSource()
            : null);
    if (source == null) return;
    try {
      _shared = source.updates.listen(
        (paths) => _importShared(source, paths),
        onError: (Object _) {},
      );
      _importShared(source, await source.initial());
    } on Object {
      // Ohne Teilen geht alles andere weiter.
    }
  }

  Future<void> _importShared(
    SharedFileSource source,
    List<String> paths,
  ) async {
    if (paths.isEmpty) return;
    try {
      await source.done();
    } on Object {
      // Nichts zu tun.
    }
    await _restored;
    if (!mounted) return;
    // Eine Datei je Teilen; weitere Kopien werden nur weggeräumt.
    for (final path in paths.skip(1)) {
      await _discard(source, path);
    }
    if (!mounted) return;
    final controller = _mobileConnectionController;
    if (!controller.isConnected) {
      _showMessage('Verbinde die App zuerst mit deinem Kassensturz-Server.');
      await _discard(source, paths.first);
      return;
    }
    if (!controller.canImportStatements) {
      _showMessage(
        'Bitte aktualisiere den Kassensturz-Server, um '
        'Kontoauszüge vom Handy zu importieren.',
      );
      await _discard(source, paths.first);
      return;
    }
    setState(() => _selectedIndex = 3);
    await importStatement(
      context,
      controller,
      picker: () => source.read(paths.first),
    );
  }

  Future<void> _discard(SharedFileSource source, String path) async {
    try {
      await source.read(path);
    } on Object {
      // Der Cache wird von Android ohnehin geleert.
    }
  }

  late final Future<void> _restored;

  /// Kürzel am App-Symbol (lange drücken). Sie zeigen keine Zahlen und
  /// speichern nichts; die App-Sperre gilt wie bei jedem Start.
  Future<void> _setUpShortcuts() async {
    final actions = widget.quickActions ?? const QuickActions();
    try {
      await actions.initialize(_onShortcut);
      await actions.setShortcutItems(const [
        ShortcutItem(
          type: shortcutExpense,
          localizedTitle: 'Ausgabe eintragen',
          icon: 'ic_launcher',
        ),
        ShortcutItem(
          type: shortcutStatement,
          localizedTitle: 'Kontoauszug importieren',
          icon: 'ic_launcher',
        ),
        ShortcutItem(
          type: shortcutReceipt,
          localizedTitle: 'Kassenbon fotografieren',
          icon: 'ic_launcher',
        ),
        ShortcutItem(
          type: shortcutTransactions,
          localizedTitle: 'Umsätze',
          icon: 'ic_launcher',
        ),
      ]);
    } on Object {
      // Ohne Kürzel (etwa in Tests oder auf älteren Geräten) geht alles andere weiter.
    }
  }

  /// Führt ein Kürzel aus, sobald die gespeicherte Verbindung geladen ist.
  Future<void> _onShortcut(String type) async {
    await _restored;
    if (!mounted) return;
    switch (type) {
      case shortcutExpense:
        await _addTransaction();
      case shortcutStatement:
        setState(() => _selectedIndex = 3);
        final controller = _mobileConnectionController;
        if (!controller.isConnected) {
          _showMessage(
            'Verbinde die App zuerst mit deinem Kassensturz-Server.',
          );
          return;
        }
        if (!controller.canImportStatements) {
          _showMessage(
            'Bitte aktualisiere den Kassensturz-Server, um '
            'Kontoauszüge vom Handy zu importieren.',
          );
          return;
        }
        await importStatement(
          context,
          controller,
          picker: widget.statementPicker,
        );
      case shortcutReceipt:
        await _scanReceipt();
      case shortcutTransactions:
        setState(() => _selectedIndex = 1);
    }
  }

  /// Öffnet, worum es in einer angetippten Mitteilung geht. Unbekannte Ziele
  /// führen zur Übersicht; dort steht jeder Hinweis mit seinen Knöpfen.
  Future<void> _openNotice(String target) async {
    await _restored;
    if (!mounted) return;
    final controller = _mobileConnectionController;
    if (!controller.isConnected) return;
    Navigator.of(context).popUntil((route) => route.isFirst);
    final cut = target.indexOf(':');
    final page = cut < 0 ? target : target.substring(0, cut);
    final detail = cut < 0 ? '' : target.substring(cut + 1);
    setState(
      () => _selectedIndex = switch (page) {
        'transactions' => 1,
        'planning' when !controller.isReadOnly => 2,
        _ => 0,
      },
    );
    final Widget? above = switch (page) {
      'contract' when controller.canManageContracts => ContractDetailPage(
        controller: controller,
        contractKey: detail,
        name: 'Vertrag',
      ),
      'triage' when controller.canTriage => TriagePage(controller: controller),
      'papers' when controller.canShowPapers => PapersPage(
        controller: controller,
      ),
      'wishes' when controller.canShowWishes => WishesPage(
        controller: controller,
      ),
      'analysis' when controller.canShowStats => AnalysisPage(
        controller: controller,
        month: DateTime.tryParse('$detail-01'),
      ),
      _ => null,
    };
    if (above != null) {
      unawaited(
        Navigator.of(
          context,
        ).push<void>(MaterialPageRoute(builder: (_) => above)),
      );
    }
    // Die Mitteilung ist oft neuer als das, was die App zuletzt geladen hat.
    await controller.loadFinancialData();
  }

  Future<void> _checkForUpdate() async {
    final update = await _updates.check();
    if (update == null || !mounted) return;
    final messenger = ScaffoldMessenger.of(context);
    messenger.showMaterialBanner(
      MaterialBanner(
        leading: const Icon(Icons.system_update_outlined),
        content: Text(
          'Kassensturz ${update.version} ist verfügbar '
          '(installiert: ${_updates.currentVersion}).',
        ),
        actions: [
          TextButton(
            onPressed: messenger.hideCurrentMaterialBanner,
            child: const Text('Später'),
          ),
          FilledButton(
            onPressed: () async {
              messenger.hideCurrentMaterialBanner();
              var opened = false;
              try {
                opened = await launchUrl(
                  Uri.parse(update.downloadUrl),
                  mode: LaunchMode.externalApplication,
                );
              } on Object {
                opened = false;
              }
              if (!opened) _showMessage('Download-Seite: ${update.pageUrl}');
            },
            child: const Text('Update laden'),
          ),
        ],
      ),
    );
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    // Die Rückkehr in die App ist der Moment, sich neu zu verbinden und frische Daten zu zeigen.
    if (state == AppLifecycleState.resumed) {
      _mobileConnectionController.refreshIfStale();
    }
  }

  @override
  void dispose() {
    _shared?.cancel();
    WidgetsBinding.instance.removeObserver(this);
    _mobileConnectionController.dispose();
    super.dispose();
  }

  static const _titles = ['Übersicht', 'Umsätze', 'Planung', 'Konten'];

  void _openTransactions() {
    setState(() => _selectedIndex = 1);
  }

  void _openAnalysis() {
    Navigator.of(context).push<void>(
      MaterialPageRoute(
        builder: (_) => AnalysisPage(controller: _mobileConnectionController),
      ),
    );
  }

  void _openSettings() {
    Navigator.of(context).push<void>(
      MaterialPageRoute(
        builder: (_) => Scaffold(
          appBar: AppBar(title: const Text('Einstellungen')),
          body: MorePage(
            controller: _mobileConnectionController,
            updates: _updates,
            appLock: widget.appLock,
            notices: _notices,
          ),
        ),
      ),
    );
  }

  void _showMessage(String message) {
    if (!mounted) return;
    ScaffoldMessenger.of(
      context,
    ).showSnackBar(SnackBar(content: Text(message)));
  }

  /// Der Plus-Knopf funktioniert auf jedem Tab; er erklärt, was fehlt,
  /// statt ausgeblendet zu werden. Er öffnet den Schnell-Eintrag für eine
  /// Ausgabe; [full] öffnet gleich den vollständigen Editor.
  Future<void> _addTransaction({bool full = false}) async {
    final controller = _mobileConnectionController;
    if (!controller.isConnected) {
      _showMessage('Verbinde die App zuerst mit deinem Kassensturz-Server.');
      return;
    }
    if (!controller.canWriteTransactions) {
      _showMessage(
        'Bitte aktualisiere den Kassensturz-Server, um Umsätze '
        'anzulegen.',
      );
      return;
    }
    if (controller.manualAccounts.isEmpty) {
      if (!controller.canCreateAccounts) {
        _showMessage(
          'Umsätze lassen sich nur auf Konten ohne Bankabruf anlegen. '
          'Lege dafür in Kassensturz ein Konto an, zum Beispiel Bargeld.',
        );
        return;
      }
      final created = await showCashAccountDialog(context, controller);
      if (!created || !mounted || controller.manualAccounts.isEmpty) return;
    }
    if (!full) {
      final result = await showQuickEntrySheet(context, controller);
      if (!mounted) return;
      if (result == QuickEntryResult.saved) {
        _showMessage('Auf dem Server gespeichert.');
        return;
      }
      if (result == QuickEntryResult.scan) {
        await _scanReceipt();
        return;
      }
      if (result != QuickEntryResult.fullEditor) return;
    }
    final saved = await Navigator.of(context).push<bool>(
      MaterialPageRoute(
        builder: (_) => TransactionEditorPage(controller: controller),
      ),
    );
    if (saved == true) _showMessage('Auf dem Server gespeichert.');
  }

  /// Kassenbon fotografieren und an eine Buchung hängen oder eintragen.
  Future<void> _scanReceipt() async {
    final controller = _mobileConnectionController;
    if (!controller.isConnected) {
      _showMessage('Verbinde die App zuerst mit deinem Kassensturz-Server.');
      return;
    }
    if (!controller.canScanReceipts) {
      _showMessage(
        'Bitte aktualisiere den Kassensturz-Server, um Kassenbons '
        'zu lesen.',
      );
      return;
    }
    await Navigator.of(context).push<void>(
      MaterialPageRoute(
        builder: (_) => ReceiptScanPage(
          controller: controller,
          picker: widget.receiptPicker ?? pickReceiptPhoto,
        ),
      ),
    );
  }

  /// The four data tabs need a server connection.
  /// Baut die Seite bei jeder Änderung des Controllers neu. Die Seite muss im
  /// Builder entstehen: Ein fertiges Widget, das hier nur durchgereicht wird,
  /// baut Flutter nicht neu, und eine Seite ohne eigenen Listener zeigte nach dem
  /// Speichern weiter den alten Stand (etwa ein geändertes Budget).
  Widget _serverData(Widget Function() page) {
    return AnimatedBuilder(
      animation: _mobileConnectionController,
      builder: (context, _) => _mobileConnectionController.isConnected
          ? page()
          : ConnectRequiredPage(onOpenSettings: _openSettings),
    );
  }

  /// Null, solange alles in Ordnung ist; der Kopf zeigt dann nur einen blauen Punkt.
  String? _statusLabel() {
    final controller = _mobileConnectionController;
    if (controller.linkState == ServerLinkState.unreachable) {
      return 'KEINE VERBINDUNG';
    }
    if (controller.isConnected) return null;
    return 'NICHT VERBUNDEN';
  }

  /// Ein Hinweis unter dem Kopf, nur gezeigt, wenn etwas Aufmerksamkeit braucht.
  Widget _notice() {
    final klar = KlarColors.of(context);
    final controller = _mobileConnectionController;
    if (!controller.isConnected) return const SizedBox.shrink();
    final String message;
    if (controller.linkState == ServerLinkState.unreachable) {
      message =
          'Server nicht erreichbar. Angezeigt wird der zuletzt geladene '
          'Stand; Änderungen brauchen eine Verbindung.';
    } else if (controller.serverNeedsUpdate) {
      message =
          'Zum Anlegen von Umsätzen bitte den Kassensturz-Server '
          'aktualisieren.';
    } else {
      return const SizedBox.shrink();
    }
    return Container(
      width: double.infinity,
      margin: const EdgeInsets.fromLTRB(20, 0, 20, 8),
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: klar.warn, width: 1.5),
      ),
      child: Text(
        message,
        style: TextStyle(color: klar.warn, fontSize: 12, height: 1.4),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final controller = _mobileConnectionController;
    final pages = [
      _serverData(
        () => LiveDashboardPage(
          controller: controller,
          onOpenTransactions: _openTransactions,
          onOpenAnalysis: _openAnalysis,
          onAddExpense: _addTransaction,
          onScanReceipt: _scanReceipt,
          onImportStatement: () => importStatement(
            context,
            controller,
            picker: widget.statementPicker,
          ),
          notices: _notices,
        ),
      ),
      _serverData(() => TransactionsPage(controller: controller)),
      _serverData(
        () => PlanningPage(
          controller: controller,
          budgets: ServerBudgetPage(controller: controller),
        ),
      ),
      _serverData(
        () => ServerAccountsPage(
          controller: controller,
          statementPicker: widget.statementPicker,
        ),
      ),
    ];

    // Zurück-Taste: erst zur Übersicht, dann wie gewohnt aus der App.
    return PopScope(
      canPop: _selectedIndex == 0,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) setState(() => _selectedIndex = 0);
      },
      child: Scaffold(
        body: SafeArea(
          bottom: false,
          child: Column(
            children: [
              AnimatedBuilder(
                animation: _mobileConnectionController,
                builder: (context, _) => _ShellHeader(
                  title: _titles[_selectedIndex],
                  status: _statusLabel(),
                  online: controller.linkState == ServerLinkState.connected,
                  onOpenSettings: _openSettings,
                ),
              ),
              AnimatedBuilder(
                animation: _mobileConnectionController,
                builder: (context, _) => _notice(),
              ),
              Expanded(
                child: RewardsGate(
                  controller: controller,
                  child: IndexedStack(index: _selectedIndex, children: pages),
                ),
              ),
            ],
          ),
        ),
        bottomNavigationBar: AnimatedBuilder(
          animation: _mobileConnectionController,
          builder: (context, _) => _ShellNavigation(
            selectedIndex: _selectedIndex,
            onSelected: (index) => setState(() => _selectedIndex = index),
            onAdd: controller.isReadOnly ? null : _addTransaction,
            showPlanning: !controller.isReadOnly,
          ),
        ),
      ),
    );
  }
}

class _ShellHeader extends StatelessWidget {
  const _ShellHeader({
    required this.title,
    required this.status,
    required this.online,
    required this.onOpenSettings,
  });

  final String title;
  final String? status;
  final bool online;
  final VoidCallback onOpenSettings;

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    return Padding(
      padding: const EdgeInsets.fromLTRB(20, 14, 20, 10),
      child: Row(
        children: [
          Expanded(
            child: Text(
              title,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: Theme.of(context).textTheme.headlineSmall,
            ),
          ),
          if (status != null) ...[
            Text(
              status!,
              style: TextStyle(
                color: klar.mutedInk,
                fontSize: 12,
                fontWeight: FontWeight.w700,
                letterSpacing: 0.6,
              ),
            ),
            const SizedBox(width: 10),
          ],
          const PrivacyButton(),
          const SizedBox(width: 8),
          Stack(
            clipBehavior: Clip.none,
            children: [
              IconButton.outlined(
                tooltip: 'Einstellungen',
                onPressed: onOpenSettings,
                style: IconButton.styleFrom(
                  foregroundColor: klar.ink,
                  minimumSize: const Size(44, 44),
                  side: BorderSide(color: klar.ink, width: 1.5),
                ),
                icon: const Icon(Icons.settings_outlined, size: 20),
              ),
              // Der Punkt meldet nur ein Problem: keine Verbindung zum Server.
              // Ein dauerhafter Punkt sah aus wie eine ungelesene Nachricht.
              if (!online)
                Positioned(
                  right: 0,
                  top: 0,
                  child: IgnorePointer(
                    child: Container(
                      width: 12,
                      height: 12,
                      decoration: BoxDecoration(
                        color: klar.warn,
                        shape: BoxShape.circle,
                        border: Border.all(color: klar.surface, width: 2),
                      ),
                    ),
                  ),
                ),
            ],
          ),
        ],
      ),
    );
  }
}

class _ShellNavigation extends StatelessWidget {
  const _ShellNavigation({
    required this.selectedIndex,
    required this.onSelected,
    required this.onAdd,
    this.showPlanning = true,
  });

  final int selectedIndex;
  final ValueChanged<int> onSelected;

  /// False auf dem Handy eines Kindes: Budgets und Verträge sind für die Erwachsenen.
  final bool showPlanning;

  /// Null auf einem Handy nur zum Lesen; der Knopf fällt dann weg.
  final VoidCallback? onAdd;

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    return Material(
      color: klar.surface,
      child: DecoratedBox(
        decoration: BoxDecoration(
          border: Border(top: BorderSide(color: klar.border)),
        ),
        child: SafeArea(
          top: false,
          child: SizedBox(
            height: 72,
            child: Row(
              children: [
                _NavigationItem(
                  label: 'Übersicht',
                  selectedIcon: Icons.home_rounded,
                  icon: Icons.home_outlined,
                  selected: selectedIndex == 0,
                  onTap: () => onSelected(0),
                ),
                _NavigationItem(
                  label: 'Umsätze',
                  selectedIcon: Icons.receipt_long_rounded,
                  tint: KlarTint.pink,
                  icon: Icons.receipt_long_outlined,
                  selected: selectedIndex == 1,
                  onTap: () => onSelected(1),
                ),
                if (onAdd != null)
                  Expanded(
                    child: Center(
                      child: IconButton.filled(
                        tooltip: 'Umsatz anlegen',
                        onPressed: onAdd,
                        style: IconButton.styleFrom(
                          backgroundColor: klar.brand,
                          foregroundColor: klar.onBrand,
                          minimumSize: const Size(52, 52),
                        ),
                        icon: const Icon(Icons.add_rounded, size: 28),
                      ),
                    ),
                  ),
                if (showPlanning)
                  _NavigationItem(
                    label: 'Planung',
                    selectedIcon: Icons.bar_chart_rounded,
                    tint: KlarTint.violet,
                    icon: Icons.bar_chart_rounded,
                    selected: selectedIndex == 2,
                    onTap: () => onSelected(2),
                  ),
                _NavigationItem(
                  label: 'Konten',
                  selectedIcon: Icons.account_balance_wallet_rounded,
                  tint: KlarTint.teal,
                  icon: Icons.account_balance_wallet_outlined,
                  selected: selectedIndex == 3,
                  onTap: () => onSelected(3),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _NavigationItem extends StatelessWidget {
  const _NavigationItem({
    required this.label,
    required this.icon,
    required this.selectedIcon,
    required this.selected,
    required this.onTap,
    this.tint,
  });

  final String label;
  final IconData icon;
  final IconData selectedIcon;

  /// Farbe des Bereichs, solange er offen ist; ohne Angabe die Akzentfarbe.
  final KlarTint? tint;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final colors = tint?.of(context);
    final color = selected ? colors?.strong ?? klar.brand : klar.mutedInk;
    return Expanded(
      // Für die Sprachausgabe: ein Knopf, der sagt, ob sein Bereich gerade offen ist.
      child: Semantics(
        button: true,
        selected: selected,
        child: InkWell(
          onTap: onTap,
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Container(
                width: 54,
                height: 30,
                decoration: BoxDecoration(
                  color: selected ? colors?.soft ?? klar.softBrand : null,
                  borderRadius: BorderRadius.circular(15),
                ),
                child: Icon(
                  selected ? selectedIcon : icon,
                  size: 22,
                  color: color,
                ),
              ),
              const SizedBox(height: 4),
              Text(
                label,
                style: TextStyle(
                  color: color,
                  fontSize: 12,
                  fontWeight: selected ? FontWeight.w700 : FontWeight.w500,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
