import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/design/category_icons.dart';
import '../../core/formatting.dart';
import '../../core/privacy.dart';
import '../../core/tile_usage.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/notifications/phone_notices.dart';
import '../../core/widgets/klar_widgets.dart';
import 'afford_sheet.dart';
import 'everyday_page.dart';
import '../accounts/account_forecast_page.dart';
import '../accounts/debt_plan_page.dart';
import '../analysis/year_review_page.dart';
import '../budget/outlook_page.dart';
import '../budget/triage_page.dart';
import '../budget/wishes_page.dart';
import '../more/categories_page.dart';
import '../more/contracts_page.dart';
import '../more/household_page.dart';
import '../more/papers_page.dart';
import '../notices/notices_page.dart';
import '../projects/projects_page.dart';
import '../rewards/challenge_card.dart';
import '../rewards/rewards_page.dart';
import 'news_card.dart';
import 'plans.dart';
import 'sync_status_card.dart';

class LiveDashboardPage extends StatelessWidget {
  const LiveDashboardPage({
    required this.controller,
    required this.onOpenTransactions,
    required this.onOpenAnalysis,
    this.onAddExpense,
    this.onScanReceipt,
    this.onImportStatement,
    this.notices,
    super.key,
  });

  final MobileConnectionController controller;
  final VoidCallback onOpenTransactions;
  final VoidCallback onOpenAnalysis;

  /// Die Schnellknöpfe unter der Kopfkarte; null blendet den Knopf aus.
  final VoidCallback? onAddExpense;
  final VoidCallback? onScanReceipt;
  final VoidCallback? onImportStatement;

  /// Für den einmaligen Hinweis auf Mitteilungen.
  final PhoneNotices? notices;

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    return AnimatedBuilder(
      animation: controller,
      builder: (context, _) {
        final data = controller.overviewData;
        if (data == null) {
          return _DashboardUnavailable(
            loading: controller.financeLoading,
            error: controller.financeError,
            onRetry: controller.loadFinancialData,
          );
        }

        final forecast = _asMap(data['forecast']);
        final month = _asMap(data['month']);
        final accounts = _asMaps(data['accounts']);
        final budgets = _asMaps(data['budgets']);
        final alerts = _asMaps(data['alerts']);
        final free = _asInt(forecast['free_cents']);
        final balance = _asInt(forecast['balance_cents']);
        final monthEnd = forecast['month_end_cents'];
        final income = _asInt(month['income_cents']);
        final expense = _asInt(month['expense_cents']).abs();
        final transactions = controller.transactionItems;
        final rewards = controller.rewards;
        final challenge = rewards?.challenge;
        final textTheme = Theme.of(context).textTheme;
        // Das Handy eines Kindes zeigt das eigene Geld des Kindes. Monat und
        // Prognose des Haushalts werden ihm nicht geschickt.
        final ownOnly = controller.isReadOnly;
        var own = 0;
        for (final account in accounts) {
          own += _asInt(account['balance_cents']);
        }

        // Alle Bereiche in einer Liste. Jede Zeile zählt mit, wie oft sie geöffnet
        // wird; die oft genutzten rücken vor.
        KlarRow tile(
          String id, {
          required IconData icon,
          required String title,
          required String subtitle,
          required VoidCallback open,
        }) => KlarRow(
          key: ValueKey('kachel-$id'),
          icon: icon,
          title: title,
          subtitle: subtitle,
          onTap: () {
            TileUsage.record(id);
            open();
          },
        );
        final tiles = <String, KlarRow>{
          if (controller.canShowStats)
            'auswertung': tile(
              'auswertung',
              icon: Icons.insights_rounded,
              title: 'Auswertung',
              subtitle: 'Kategorien und Verlauf',
              open: onOpenAnalysis,
            ),
          // Erwachsene haben dafür den Schnellknopf oben.
          if (ownOnly && controller.canAfford)
            'leisten': tile(
              'leisten',
              icon: Icons.shopping_bag_outlined,
              title: 'Leisten?',
              subtitle: 'Kann ich mir das leisten?',
              open: () => showAffordSheet(context, controller: controller),
            ),
          if (!ownOnly && controller.canShowWishes)
            'wuensche': tile(
              'wuensche',
              icon: Icons.hourglass_empty_rounded,
              title: 'Wunschliste',
              subtitle: 'Erst ein paar Tage warten',
              open: () => _push(context, WishesPage(controller: controller)),
            ),
          if (!ownOnly && controller.canShowEveryday)
            'alltag': tile(
              'alltag',
              icon: Icons.shopping_cart_outlined,
              title: 'Alltag',
              subtitle: 'Was die Prognose für den Alltag rechnet',
              open: () => _push(context, EverydayPage(controller: controller)),
            ),
          if (!ownOnly && controller.canWriteTransactions)
            'vertraege': tile(
              'vertraege',
              icon: Icons.description_outlined,
              title: 'Verträge',
              subtitle: 'Fixkosten und Kündigungen',
              open: () => _push(
                context,
                Scaffold(
                  appBar: AppBar(title: const Text('Verträge')),
                  body: ContractsView(controller: controller),
                ),
              ),
            ),
          if (!ownOnly && controller.canShowProjects)
            'projekte': tile(
              'projekte',
              icon: Icons.folder_open_rounded,
              title: 'Projekte',
              subtitle: 'Urlaub, Umbau und Co.',
              open: () => _push(context, ProjectsPage(controller: controller)),
            ),
          if (!ownOnly &&
              controller.canShareExpenses &&
              data['household'] is Map)
            'haushalt': tile(
              'haushalt',
              icon: Icons.people_outline_rounded,
              title: 'Haushalt',
              subtitle: 'Geteilte Ausgaben und Ausgleich',
              open: () => _push(context, HouseholdPage(controller: controller)),
            ),
          if (controller.canShowPapers)
            'steuer': tile(
              'steuer',
              icon: Icons.receipt_long_outlined,
              title: 'Steuer',
              subtitle: 'Steuer und Garantien',
              open: () => _push(context, PapersPage(controller: controller)),
            ),
          if (!ownOnly && controller.canShowOutlook)
            'voraus': tile(
              'voraus',
              icon: Icons.trending_up_rounded,
              title: 'Zwölf Monate voraus',
              subtitle: 'Prognose mit „Was wäre, wenn“',
              open: () => _push(context, OutlookPage(controller: controller)),
            ),
          if (!ownOnly && controller.canPlanDebts)
            'schulden': tile(
              'schulden',
              icon: Icons.flag_outlined,
              title: 'Schuldenplan',
              subtitle: 'Was zuerst abbezahlen?',
              open: () => _push(context, DebtPlanPage(controller: controller)),
            ),
          if (!ownOnly && controller.canShowYear)
            'jahr': tile(
              'jahr',
              icon: Icons.calendar_month_rounded,
              title: 'Jahresrückblick',
              subtitle: 'Das Jahr ${DateTime.now().year} in Zahlen',
              open: () => _push(
                context,
                YearReviewPage(
                  controller: controller,
                  year: DateTime.now().year,
                ),
              ),
            ),
          if (controller.canManage)
            'kategorien': tile(
              'kategorien',
              icon: Icons.category_outlined,
              title: 'Kategorien',
              subtitle: controller.canManageRules
                  ? 'Kategorien, Regeln, Gelerntes'
                  : 'Kategorien und Gelerntes',
              open: () =>
                  _push(context, CategoriesPage(controller: controller)),
            ),
          if (rewards != null && rewards.enabled)
            'erfolge': tile(
              'erfolge',
              icon: Icons.emoji_events_outlined,
              title: 'Erfolge',
              subtitle:
                  '${rewards.earned} von ${rewards.badges.length} Abzeichen',
              open: () => _push(context, RewardsPage(controller: controller)),
            ),
        };

        final triage =
            !ownOnly && controller.canTriage && controller.triageTotal > 0;
        // Der Bankabruf steht unten, außer er braucht gerade eine Antwort.
        final sync = controller.syncStatus;
        final syncShown = sync != null && sync.sources > 0;
        final syncUrgent =
            syncShown &&
            (controller.bankQuestion != null ||
                sync.problems.isNotEmpty ||
                sync.renewals.isNotEmpty);

        // Was man am häufigsten tut, mit einem Tipp. Ein Kind trägt nichts ein.
        final quick = <Widget>[
          if (!ownOnly) ...[
            if (onAddExpense case final add?
                when controller.canWriteTransactions)
              QuickAction(
                icon: Icons.add_rounded,
                label: 'Ausgabe',
                primary: true,
                onTap: add,
              ),
            if (onScanReceipt case final scan? when controller.canScanReceipts)
              QuickAction(
                icon: Icons.document_scanner_outlined,
                label: 'Kassenbon',
                onTap: scan,
              ),
            if (onImportStatement case final import?
                when controller.canImportStatements)
              QuickAction(
                icon: Icons.upload_file_rounded,
                label: 'Auszug',
                onTap: import,
              ),
            if (controller.canAfford)
              QuickAction(
                icon: Icons.shopping_bag_outlined,
                label: 'Leisten?',
                onTap: () => showAffordSheet(context, controller: controller),
              ),
          ],
        ];

        return RefreshIndicator(
          onRefresh: controller.loadFinancialData,
          child: ListView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
            children: [
              if (ownOnly)
                HeroCard(label: 'Dein Geld', amount: formatEuro(own / 100))
              else
                _FreeCard(
                  controller: controller,
                  free: free,
                  income: income,
                  expense: expense,
                  note: monthEnd is int
                      ? 'Kontostand ${formatEuro(balance / 100)} · '
                            'Monatsende ${formatEuro(monthEnd / 100)}'
                      : 'Kontostand ${formatEuro(balance / 100)}',
                ),
              if (quick.isNotEmpty) ...[
                const SizedBox(height: 18),
                Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    for (final action in quick) Expanded(child: action),
                  ],
                ),
              ],
              if (alerts.isNotEmpty || triage) ...[
                const SizedBox(height: 16),
                _Attention(
                  alerts: alerts,
                  row: (alert) => _AlertRow(
                    alert: alert,
                    onAction:
                        controller.canManagePlans ||
                            (controller.canShowAccountForecast &&
                                dispoAccountOfAlert(alert) != null)
                        ? (action) async {
                            final account = dispoAccountOfAlert(alert);
                            if (action == 'wish') {
                              _push(
                                context,
                                WishesPage(controller: controller),
                              );
                            } else if (action == 'forecast' &&
                                account != null) {
                              await showAccountForecastPage(
                                context,
                                controller: controller,
                                accountId: account,
                              );
                            } else if (controller.canManagePlans) {
                              await runAlertAction(
                                context,
                                controller,
                                alert,
                                action,
                              );
                            }
                          }
                        : null,
                  ),
                  // Nur was gerade deine Hilfe braucht.
                  todo: triage
                      ? KlarRow(
                          icon: Icons.inbox_outlined,
                          title: controller.triageTotal == 1
                              ? 'Eine Buchung zuordnen'
                              : '${controller.triageTotal} Buchungen zuordnen',
                          subtitle: controller.triageExpenseCents > 0
                              ? '${formatEuro(controller.triageExpenseCents / 100)} '
                                    'Ausgaben ohne richtige Kategorie'
                              : 'Noch ohne richtige Kategorie',
                          onTap: () => _push(
                            context,
                            TriagePage(controller: controller),
                          ),
                        )
                      : null,
                ),
              ],
              if (syncUrgent) ...[
                const SizedBox(height: 18),
                SyncStatusCard(controller: controller),
              ],
              if (notices case final notices?)
                NoticesOffer(controller: controller, notices: notices),
              if (controller.news != null) ...[
                const SizedBox(height: 18),
                NewsCard(controller: controller),
              ],
              if (accounts.isEmpty)
                const QuietMessage(
                  'Auf dem Server sind noch keine Konten angelegt.',
                ),
              // Budgets stehen unter Planung. Ein Kind hat diesen Tab nicht und
              // sieht seine Budgets deshalb hier.
              if (ownOnly && budgets.isNotEmpty) ...[
                const SizedBox(height: 26),
                const SectionTitle('Budgets'),
                const SizedBox(height: 8),
                for (final budget in budgets) _BudgetRow(budget: budget),
              ],
              const SizedBox(height: 22),
              SectionTitle(
                'Letzte Umsätze',
                action: 'Alle',
                onAction: onOpenTransactions,
              ),
              const SizedBox(height: 6),
              if (transactions.isEmpty && controller.financeLoading)
                const Padding(
                  padding: EdgeInsets.symmetric(vertical: 20),
                  child: Center(child: CircularProgressIndicator()),
                )
              else if (transactions.isEmpty)
                const QuietMessage('Noch keine Buchungen vorhanden.')
              else
                ListCard(
                  children: [
                    for (final transaction in transactions.take(5))
                      _TransactionRow(
                        transaction: transaction,
                        icon: controller.iconOf(transaction['category']),
                      ),
                  ],
                ),
              if (tiles.isNotEmpty) ...[
                const SizedBox(height: 22),
                _Areas(tiles: tiles),
              ],
              if (!ownOnly)
                PlansSection(
                  controller: controller,
                  plans: _asMap(data['plans']),
                ),
              if (challenge != null) ...[
                const SizedBox(height: 22),
                InkWell(
                  borderRadius: BorderRadius.circular(16),
                  onTap: () =>
                      _push(context, RewardsPage(controller: controller)),
                  child: ChallengeCard(challenge: challenge),
                ),
              ],
              if (syncShown && !syncUrgent) ...[
                const SizedBox(height: 22),
                SyncStatusCard(controller: controller),
              ],
              if (controller.financeError != null) ...[
                const SizedBox(height: 12),
                Text(
                  controller.financeError!,
                  style: textTheme.bodySmall?.copyWith(color: klar.warn),
                ),
              ],
            ],
          ),
        );
      },
    );
  }

  static Map<String, dynamic> _asMap(dynamic value) =>
      value is Map ? Map<String, dynamic>.from(value) : <String, dynamic>{};

  static List<Map<String, dynamic>> _asMaps(dynamic value) {
    if (value is! List) return const [];
    return value.whereType<Map>().map(Map<String, dynamic>.from).toList();
  }
}

int _asInt(dynamic value) => value is int ? value : 0;

class _DashboardUnavailable extends StatelessWidget {
  const _DashboardUnavailable({
    required this.loading,
    required this.error,
    required this.onRetry,
  });

  final bool loading;
  final String? error;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(28),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(
              loading ? Icons.sync_rounded : Icons.cloud_off_outlined,
              size: 30,
              color: klar.ink,
            ),
            const SizedBox(height: 14),
            Text(
              loading
                  ? 'Finanzdaten werden geladen'
                  : 'Finanzdaten sind gerade nicht verfügbar',
              textAlign: TextAlign.center,
              style: textTheme.titleMedium,
            ),
            if (error != null) ...[
              const SizedBox(height: 7),
              Text(
                error!,
                textAlign: TextAlign.center,
                style: textTheme.bodySmall,
              ),
            ],
            const SizedBox(height: 14),
            OutlinedButton.icon(
              onPressed: loading ? null : onRetry,
              icon: const Icon(Icons.refresh_rounded, size: 18),
              label: const Text('Erneut versuchen'),
            ),
          ],
        ),
      ),
    );
  }
}

void _push(BuildContext context, Widget page) =>
    Navigator.of(context).push<void>(MaterialPageRoute(builder: (_) => page));

/// Die Kopfkarte der Übersicht: was frei ist, mit dem Kontostand der letzten Wochen
/// als Linie. Ohne Verlauf zeigt ein Balken, wie viel der Einnahmen weg ist.
class _FreeCard extends StatefulWidget {
  const _FreeCard({
    required this.controller,
    required this.free,
    required this.income,
    required this.expense,
    required this.note,
  });

  final MobileConnectionController controller;
  final int free;
  final int income;
  final int expense;
  final String note;

  @override
  State<_FreeCard> createState() => _FreeCardState();
}

class _FreeCardState extends State<_FreeCard> {
  @override
  void initState() {
    super.initState();
    // Nur einmal: Danach frischt der Controller die Auswertung selbst mit auf.
    WidgetsBinding.instance.addPostFrameCallback((_) {
      final controller = widget.controller;
      if (mounted && controller.canShowStats && controller.stats == null) {
        controller.loadStats();
      }
    });
  }

  @override
  Widget build(BuildContext context) {
    final income = widget.income;
    final expense = widget.expense;
    final curve = LiveDashboardPage._asMap(
      widget.controller.stats?['balance_curve'],
    );
    return HeroCard(
      label: 'Frei verfügbar',
      amount: formatEuro(widget.free / 100),
      size: 46,
      curve: [
        for (final point in LiveDashboardPage._asMaps(curve['points']))
          if (point['forecast'] != true) _asInt(point['cents']).toDouble(),
      ],
      progress: income <= 0
          ? 0.0
          : (expense / income).clamp(0.0, 1.0).toDouble(),
      over: income > 0 && expense > income,
      figures: [
        ('Einnahmen', formatEuro(income / 100)),
        ('Ausgaben', formatEuro(expense / 100)),
      ],
      note: widget.note,
    );
  }
}

/// Die meistgenutzten Bereiche; der Rest kommt auf Knopfdruck dazu.
class _Areas extends StatefulWidget {
  const _Areas({required this.tiles});

  final Map<String, KlarRow> tiles;

  /// So viele Zeilen stehen da, bevor man alle aufklappt.
  static const shown = 4;

  @override
  State<_Areas> createState() => _AreasState();
}

class _AreasState extends State<_Areas> {
  bool _all = false;

  @override
  Widget build(BuildContext context) {
    final tiles = widget.tiles;
    // Für eine einzelne Zeile lohnt sich kein Aufklappen.
    final foldable = tiles.length > _Areas.shown + 1;
    return ValueListenableBuilder<Map<String, int>>(
      valueListenable: TileUsage.counts,
      builder: (context, counts, _) {
        final order = TileUsage.order([...tiles.keys], counts);
        return Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            SectionTitle(
              'Bereiche',
              action: !foldable
                  ? null
                  : _all
                  ? 'Weniger'
                  : 'Alle ${tiles.length}',
              onAction: () => setState(() => _all = !_all),
            ),
            const SizedBox(height: 6),
            ListCard(
              children: [
                for (final id
                    in foldable && !_all ? order.take(_Areas.shown) : order)
                  tiles[id]!,
              ],
            ),
          ],
        );
      },
    );
  }
}

/// Was Aufmerksamkeit braucht, in einer Karte: der dringendste Hinweis als eine
/// Zeile, alle anderen und die Erklärungen erst auf einen Tipp.
class _Attention extends StatefulWidget {
  const _Attention({required this.alerts, required this.row, this.todo});

  final List<Map<String, dynamic>> alerts;
  final Widget Function(Map<String, dynamic> alert) row;
  final Widget? todo;

  @override
  State<_Attention> createState() => _AttentionState();
}

class _AttentionState extends State<_Attention> {
  bool _open = false;

  static int _rank(Map<String, dynamic> alert) => switch (alert['level']) {
    'critical' => 0,
    'warning' => 1,
    _ => 2,
  };

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    final alerts = [
      for (var rank = 0; rank < 3; rank++)
        ...widget.alerts.where((alert) => _rank(alert) == rank),
    ];
    return ListCard(
      children: [
        if (alerts.isNotEmpty)
          Semantics(
            button: true,
            expanded: _open,
            child: InkWell(
              onTap: () => setState(() => _open = !_open),
              child: ConstrainedBox(
                constraints: const BoxConstraints(minHeight: 52),
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(14, 10, 12, 10),
                  child: Row(
                    children: [
                      _AlertDot(alerts.first),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Text(
                          _open ? 'Hinweise' : _alertTitle(alerts.first),
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                          style: textTheme.titleMedium,
                        ),
                      ),
                      if (!_open && alerts.length > 1) ...[
                        const SizedBox(width: 8),
                        Text(
                          '+${alerts.length - 1}',
                          style: textTheme.bodyMedium,
                        ),
                      ],
                      const SizedBox(width: 4),
                      Icon(
                        _open
                            ? Icons.expand_less_rounded
                            : Icons.expand_more_rounded,
                        color: klar.mutedInk,
                      ),
                    ],
                  ),
                ),
              ),
            ),
          ),
        if (_open)
          for (final alert in alerts) widget.row(alert),
        ?widget.todo,
      ],
    );
  }
}

/// Orange heißt dringend, Grau nur zur Kenntnis.
class _AlertDot extends StatelessWidget {
  const _AlertDot(this.alert);

  final Map<String, dynamic> alert;

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final urgent = _isUrgent(alert);
    return Semantics(
      label: urgent ? 'Dringend' : null,
      child: Container(
        width: 9,
        height: 9,
        decoration: BoxDecoration(
          color: urgent ? klar.warn : klar.fieldBorder,
          shape: BoxShape.circle,
        ),
      ),
    );
  }
}

String _alertTitle(Map<String, dynamic> alert) =>
    PrivacyMode.mask(alert['title']?.toString() ?? 'Hinweis');

bool _isUrgent(Map<String, dynamic> alert) =>
    alert['level'] == 'critical' || alert['level'] == 'warning';

class _BudgetRow extends StatelessWidget {
  const _BudgetRow({required this.budget});

  final Map<String, dynamic> budget;

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    final limit = _asInt(budget['limit_cents']);
    final spent = _asInt(budget['spent_cents']);
    final remaining = _asInt(budget['remaining_cents']);
    final progress = limit <= 0
        ? 0.0
        : (spent / limit).clamp(0.0, 1.0).toDouble();
    final isOver = budget['state'] == 'over';

    return Padding(
      padding: const EdgeInsets.only(bottom: 14),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  budget['name']?.toString() ?? 'Kategorie',
                  style: textTheme.bodyLarge,
                ),
              ),
              Text(
                isOver
                    ? '${formatEuro(remaining.abs() / 100)} drüber'
                    : '${formatEuro(remaining / 100)} übrig',
                style: textTheme.bodyMedium?.copyWith(
                  color: isOver ? klar.warn : klar.mutedInk,
                  fontWeight: isOver ? FontWeight.w600 : FontWeight.w400,
                ),
              ),
            ],
          ),
          const SizedBox(height: 6),
          ThickBar(value: progress, over: isOver),
        ],
      ),
    );
  }
}

class _AlertRow extends StatelessWidget {
  const _AlertRow({required this.alert, this.onAction});

  final Map<String, dynamic> alert;
  final Future<void> Function(String action)? onAction;

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final message = PrivacyMode.mask(alert['message']?.toString() ?? '');
    final actions = alert['actions'] is List
        ? (alert['actions'] as List)
              .whereType<String>()
              .where(knownPlanActions.contains)
              .toList()
        : const <String>[];
    final expense = planOfAlert(alert)?.kind != 'expected';
    final act = onAction;

    return Padding(
      padding: const EdgeInsets.all(14),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Padding(
            padding: const EdgeInsets.only(top: 6),
            child: _AlertDot(alert),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(_alertTitle(alert), style: textTheme.titleMedium),
                if (message.isNotEmpty) ...[
                  const SizedBox(height: 3),
                  Text(message, style: textTheme.bodyMedium),
                ],
                if (act != null && actions.isNotEmpty)
                  Padding(
                    padding: const EdgeInsets.only(top: 8),
                    child: Wrap(
                      spacing: 8,
                      children: [
                        for (final action in actions)
                          SoftButton(
                            label: planActionLabel(action, expense: expense),
                            onPressed: () => act(action),
                          ),
                      ],
                    ),
                  ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _TransactionRow extends StatelessWidget {
  const _TransactionRow({required this.transaction, required this.icon});

  final IconData? icon;

  final Map<String, dynamic> transaction;

  @override
  Widget build(BuildContext context) {
    final amount = _asInt(transaction['amount_cents']);
    final category = transaction['category'];
    final categoryName = category is Map ? category['name']?.toString() : null;
    final counterparty = transaction['counterparty']?.toString() ?? '';
    final purpose = transaction['purpose']?.toString() ?? '';
    final title = counterparty.isNotEmpty
        ? counterparty
        : purpose.isNotEmpty
        ? purpose
        : 'Buchung';
    final detail = <String>[
      if (categoryName != null && categoryName.isNotEmpty) categoryName,
      if (transaction['booking_date'] is String)
        formatShortDate(transaction['booking_date'] as String),
    ].join(' · ');

    return EntryRow(
      title: title,
      detail: detail.isEmpty ? 'Buchung' : detail,
      amount: formatSignedEuro(amount / 100),
      positive: amount > 0,
      icon: icon,
    );
  }
}
