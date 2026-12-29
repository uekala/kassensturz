import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/design/category_looks.dart';
import '../../core/design/klar_tint.dart';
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

        // Alle Bereiche als große Kacheln statt verstreuter Knöpfe und Links. Jede
        // Kachel zählt mit, wie oft sie geöffnet wird; die oft genutzten rücken vor.
        KlarTile tile(
          String id, {
          required IconData icon,
          required String title,
          required String subtitle,
          required VoidCallback open,
        }) => KlarTile(
          key: ValueKey('kachel-$id'),
          tint: _areaTints[id] ?? KlarTint.slate,
          icon: icon,
          title: title,
          subtitle: subtitle,
          onTap: () {
            TileUsage.record(id);
            open();
          },
        );
        final tiles = <String, KlarTile>{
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

        // Was man am häufigsten tut, mit einem Tipp. Ein Kind trägt nichts ein.
        final quick = <Widget>[
          if (!ownOnly) ...[
            if (onAddExpense case final add?
                when controller.canWriteTransactions)
              QuickAction(
                icon: Icons.add_rounded,
                label: 'Ausgabe',
                tint: KlarTint.blue,
                onTap: add,
              ),
            if (onScanReceipt case final scan? when controller.canScanReceipts)
              QuickAction(
                icon: Icons.document_scanner_outlined,
                label: 'Kassenbon',
                tint: KlarTint.pink,
                onTap: scan,
              ),
            if (onImportStatement case final import?
                when controller.canImportStatements)
              QuickAction(
                icon: Icons.upload_file_rounded,
                label: 'Auszug',
                tint: KlarTint.teal,
                onTap: import,
              ),
            if (controller.canAfford)
              QuickAction(
                icon: Icons.shopping_bag_outlined,
                label: 'Leisten?',
                tint: KlarTint.violet,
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
                HeroCard(
                  label: 'Frei verfügbar',
                  amount: formatEuro(free / 100),
                  size: 46,
                  progress: income <= 0
                      ? 0.0
                      : (expense / income).clamp(0.0, 1.0).toDouble(),
                  over: income > 0 && expense > income,
                  figures: [
                    ('Ausgaben', formatEuro(expense / 100)),
                    ('Einnahmen', formatEuro(income / 100)),
                  ],
                  note: monthEnd is int
                      ? 'Kontostand ${formatEuro(balance / 100)} · '
                            'Monatsende ${formatEuro(monthEnd / 100)}'
                      : 'Kontostand ${formatEuro(balance / 100)}',
                ),
              if (quick.isNotEmpty) ...[
                const SizedBox(height: 14),
                Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    for (final action in quick) Expanded(child: action),
                  ],
                ),
              ],
              if (notices case final notices?)
                NoticesOffer(controller: controller, notices: notices),
              if (controller.news != null) ...[
                const SizedBox(height: 18),
                NewsCard(controller: controller),
              ],
              if (controller.syncStatus != null &&
                  controller.syncStatus!.sources > 0) ...[
                const SizedBox(height: 18),
                SyncStatusCard(controller: controller),
              ],
              // Zu tun: nur was gerade deine Hilfe braucht, je mit einem Knopf.
              if (!ownOnly &&
                  controller.canTriage &&
                  controller.triageTotal > 0) ...[
                const SizedBox(height: 18),
                _TodoCard(
                  title: controller.triageTotal == 1
                      ? 'Eine Buchung zuordnen'
                      : '${controller.triageTotal} Buchungen zuordnen',
                  subtitle: controller.triageExpenseCents > 0
                      ? '${formatEuro(controller.triageExpenseCents / 100)} '
                            'Ausgaben ohne richtige Kategorie'
                      : 'Noch ohne richtige Kategorie',
                  action: 'Los',
                  onTap: () =>
                      _push(context, TriagePage(controller: controller)),
                ),
              ],
              if (challenge != null) ...[
                const SizedBox(height: 12),
                InkWell(
                  borderRadius: BorderRadius.circular(16),
                  onTap: () =>
                      _push(context, RewardsPage(controller: controller)),
                  child: ChallengeCard(challenge: challenge),
                ),
              ],
              if (alerts.isNotEmpty) ...[
                const SizedBox(height: 12),
                _Alerts(
                  alerts: alerts,
                  row: (alert, short) => _AlertRow(
                    alert: alert,
                    short: short,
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
                ),
              ],
              if (tiles.isNotEmpty) ...[
                const SizedBox(height: 18),
                _Areas(tiles: tiles),
              ],
              if (!ownOnly)
                PlansSection(
                  controller: controller,
                  plans: _asMap(data['plans']),
                ),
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
              if (transactions.isEmpty && controller.financeLoading)
                const Padding(
                  padding: EdgeInsets.symmetric(vertical: 20),
                  child: Center(child: CircularProgressIndicator()),
                )
              else if (transactions.isEmpty)
                const QuietMessage('Noch keine Buchungen vorhanden.')
              else
                for (var index = 0; index < 5; index++)
                  if (index < transactions.length) ...[
                    if (index > 0) const Divider(height: 1),
                    _TransactionRow(
                      transaction: transactions[index],
                      look: controller.lookOf(transactions[index]['category']),
                    ),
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

/// Eine Karte für etwas, das gerade deine Hilfe braucht.
class _TodoCard extends StatelessWidget {
  const _TodoCard({
    required this.title,
    required this.subtitle,
    required this.action,
    required this.onTap,
  });

  final String title;
  final String subtitle;
  final String action;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    return Material(
      color: klar.softWarn,
      borderRadius: BorderRadius.circular(16),
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 12, 12, 12),
          child: Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      title,
                      style: TextStyle(
                        color: klar.onSoftWarn,
                        fontSize: 15,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      subtitle,
                      style: TextStyle(color: klar.onSoftWarn, fontSize: 12),
                    ),
                  ],
                ),
              ),
              const SizedBox(width: 10),
              FilledButton(
                onPressed: onTap,
                style: FilledButton.styleFrom(
                  backgroundColor: klar.warn,
                  foregroundColor: klar.onBrand,
                  visualDensity: VisualDensity.compact,
                ),
                child: Text(action),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// Die feste Farbe je Bereich.
const _areaTints = {
  'auswertung': KlarTint.blue,
  'leisten': KlarTint.violet,
  'wuensche': KlarTint.pink,
  'alltag': KlarTint.teal,
  'vertraege': KlarTint.violet,
  'projekte': KlarTint.yellow,
  'haushalt': KlarTint.sky,
  'steuer': KlarTint.slate,
  'voraus': KlarTint.green,
  'schulden': KlarTint.pink,
  'jahr': KlarTint.sky,
  'kategorien': KlarTint.teal,
  'erfolge': KlarTint.yellow,
};

/// Die meistgenutzten Bereiche; der Rest kommt auf Knopfdruck dazu.
class _Areas extends StatefulWidget {
  const _Areas({required this.tiles});

  final Map<String, KlarTile> tiles;

  /// So viele Kacheln stehen da, bevor man alle aufklappt.
  static const shown = 6;

  @override
  State<_Areas> createState() => _AreasState();
}

class _AreasState extends State<_Areas> {
  bool _all = false;

  @override
  Widget build(BuildContext context) {
    final tiles = widget.tiles;
    // Für eine einzelne Kachel lohnt sich kein Knopf.
    final foldable = tiles.length > _Areas.shown + 1;
    return ValueListenableBuilder<Map<String, int>>(
      valueListenable: TileUsage.counts,
      builder: (context, counts, _) {
        final order = TileUsage.order([...tiles.keys], counts);
        return Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const SectionTitle('Bereiche'),
            const SizedBox(height: 10),
            TileGrid(
              children: [
                for (final id
                    in foldable && !_all ? order.take(_Areas.shown) : order)
                  tiles[id]!,
              ],
            ),
            if (foldable) ...[
              const SizedBox(height: 10),
              SoftButton(
                icon: _all ? Icons.expand_less_rounded : Icons.apps_rounded,
                label: _all
                    ? 'Weniger anzeigen'
                    : 'Alle ${tiles.length} Bereiche',
                onPressed: () => setState(() => _all = !_all),
              ),
            ],
          ],
        );
      },
    );
  }
}

/// Hinweise, die dringenden zuerst. Zugeklappt stehen nur zwei da, kurz gefasst.
class _Alerts extends StatefulWidget {
  const _Alerts({required this.alerts, required this.row});

  final List<Map<String, dynamic>> alerts;
  final Widget Function(Map<String, dynamic> alert, bool short) row;

  static const shown = 2;

  @override
  State<_Alerts> createState() => _AlertsState();
}

class _AlertsState extends State<_Alerts> {
  bool _all = false;

  @override
  Widget build(BuildContext context) {
    final alerts = [
      ...widget.alerts.where(_isUrgent),
      ...widget.alerts.where((alert) => !_isUrgent(alert)),
    ];
    final foldable = alerts.length > _Alerts.shown;
    final short = foldable && !_all;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        for (final alert in short ? alerts.take(_Alerts.shown) : alerts)
          widget.row(alert, short),
        if (foldable)
          SoftButton(
            icon: _all
                ? Icons.expand_less_rounded
                : Icons.notifications_none_rounded,
            label: _all ? 'Weniger anzeigen' : 'Alle ${alerts.length} Hinweise',
            onPressed: () => setState(() => _all = !_all),
          ),
      ],
    );
  }
}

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
  const _AlertRow({required this.alert, this.onAction, this.short = false});

  /// Nur die ersten Zeilen der Erklärung.
  final bool short;

  final Map<String, dynamic> alert;
  final Future<void> Function(String action)? onAction;

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    final urgent = _isUrgent(alert);
    final info = KlarTint.sky.of(context);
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
      padding: const EdgeInsets.only(bottom: 8),
      child: Container(
        padding: const EdgeInsets.all(13),
        decoration: BoxDecoration(
          color: urgent ? klar.softWarn : info.soft,
          borderRadius: BorderRadius.circular(16),
        ),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(
              urgent ? Icons.warning_amber_rounded : Icons.info_outline_rounded,
              color: urgent ? klar.warn : info.strong,
              size: 20,
            ),
            const SizedBox(width: 10),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    PrivacyMode.mask(alert['title']?.toString() ?? 'Hinweis'),
                    style: textTheme.titleMedium,
                  ),
                  if (message.isNotEmpty) ...[
                    const SizedBox(height: 3),
                    Text(
                      message,
                      maxLines: short ? 2 : null,
                      overflow: short ? TextOverflow.ellipsis : null,
                      style: textTheme.bodyMedium?.copyWith(
                        color: urgent ? klar.onSoftWarn : null,
                      ),
                    ),
                  ],
                  if (act != null && actions.isNotEmpty)
                    Padding(
                      padding: const EdgeInsets.only(top: 6),
                      child: Wrap(
                        spacing: 8,
                        children: [
                          for (final action in actions)
                            FilledButton(
                              onPressed: () => act(action),
                              style: FilledButton.styleFrom(
                                backgroundColor: klar.surface,
                                foregroundColor: urgent
                                    ? klar.warn
                                    : info.strong,
                                minimumSize: const Size(48, 40),
                                padding: const EdgeInsets.symmetric(
                                  horizontal: 14,
                                  vertical: 8,
                                ),
                              ),
                              child: Text(
                                planActionLabel(action, expense: expense),
                              ),
                            ),
                        ],
                      ),
                    ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _TransactionRow extends StatelessWidget {
  const _TransactionRow({required this.transaction, required this.look});

  final CategoryLook look;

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
      look: look,
    );
  }
}
