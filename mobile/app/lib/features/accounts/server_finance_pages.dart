import 'package:material_ui/material_ui.dart';

import '../../core/design/app_appearance.dart';
import '../../core/design/app_theme.dart';
import '../../core/design/category_looks.dart';
import '../../core/design/klar_tint.dart';
import '../../core/formatting.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/widgets/klar_widgets.dart';
import '../analysis/category_transactions_page.dart';
import '../budget/budget_editor_sheet.dart';
import '../budget/strategy_sheet.dart';
import '../budget/triage_page.dart';
import '../more/changes_page.dart';
import '../more/household_page.dart';
import '../more/manage_sheets.dart';
import '../projects/projects_page.dart';
import 'account_edit_sheet.dart';
import 'account_appearance_editor.dart';
import 'account_forecast_page.dart';
import 'account_value_sheet.dart';
import 'holdings_page.dart';
import 'loan_sheet.dart';
import 'loans_page.dart';
import 'paypal_credit_page.dart';
import 'net_worth_trend.dart';
import 'overdraft_sheet.dart';
import 'statement_import.dart';

/// Konten, wie der Server sie meldet; verwaltet werden sie in der Weboberfläche.
class ServerAccountsPage extends StatelessWidget {
  const ServerAccountsPage({
    required this.controller,
    this.statementPicker = pickStatementFile,
    this.groupKey,
    super.key,
  });

  final MobileConnectionController controller;

  /// Null: alle Gruppen als Kacheln. Sonst nur die Konten dieser Gruppe, wie sie
  /// die Seite hinter einer Kachel zeigt.
  final String? groupKey;

  /// Woher ein Kontoauszug kommt; in Tests ersetzt.
  final StatementPicker statementPicker;

  @override
  Widget build(BuildContext context) => ValueListenableBuilder<Appearance>(
    valueListenable: AppAppearance.preferences,
    builder: (context, appearance, _) =>
        _build(context, appearance.accountList),
  );

  Widget _build(BuildContext context, bool asList) {
    final klar = KlarColors.of(context);
    final data = controller.overviewData;
    final accounts = _maps(data?['accounts']);
    final textTheme = Theme.of(context).textTheme;
    // Das Taschengeld eines Kindes ist eine Abmachung, kein Geld auf der Bank; es
    // zählt nicht zum Vermögen der Erwachsenen.
    final known = accounts
        .where(
          (item) =>
              item['balance_known'] == true &&
              (controller.isReadOnly ||
                  (!_isPocket(item) && item['in_net_worth'] != false)),
        )
        .toList();
    final total = known.fold<int>(
      0,
      (sum, item) => sum + _integer(item['balance_cents']),
    );
    // Ältere Server senden keine Gruppe; sie kennen nur Alltagskonten,
    // Rücklagen und Depots.
    String groupOf(Map<String, dynamic> item) {
      if (_isPocket(item)) return 'taschengeld';
      if (item case {
        'account_category_id': final int id,
        'account_category_name': final String name,
      } when name.isNotEmpty) {
        return 'category-$id';
      }
      final group = item['group'];
      if (group is String && _groupLabels.containsKey(group)) return group;
      if (item['type'] == 'depot') return 'depots';
      return item['in_forecast'] != false ? 'alltag' : 'ruecklagen';
    }

    final byGroup = {
      for (final key in _groupLabels.keys) key: <Map<String, dynamic>>[],
    };
    final titles = {..._groupLabels, 'taschengeld': 'Taschengeld'};
    for (final item in accounts) {
      final key = groupOf(item);
      byGroup.putIfAbsent(key, () => []).add(item);
      titles.putIfAbsent(
        key,
        () => _string(item['account_category_name'], 'Weitere Konten'),
      );
    }
    // Mit einem Haushalt sendet der Server nur die Konten dieser Person
    // und die gemeinsamen; das sagen und kennzeichnen, welches welches ist.
    final household = data?['household'];
    final split = household is Map && household['private_accounts'] == true;
    final person = household is Map ? household['person'] : null;
    final viewer = person is Map ? _string(person['name'], '') : '';
    final String scope;
    if (controller.isReadOnly) {
      scope = 'Das ist dein Geld. Ändern können es nur die Erwachsenen.';
    } else if (viewer.isEmpty) {
      scope = 'Du siehst hier nur die gemeinsamen Konten.';
    } else {
      scope = 'Du siehst deine eigenen und die gemeinsamen Konten ($viewer).';
    }
    // Was zwischen dieser Person und den anderen aus geteilten Ausgaben offen ist.
    final open = household is Map ? household['balances'] : null;
    final owed = _maps(open).map(_owedLine).toList();

    Widget panelFor(Map<String, dynamic> account) => _AccountPanel(
      account: account,
      controller: controller,
      showOwnership: split,
      onTap: _accountTap(context, controller, account),
      onEdit: controller.canManageAccounts && account['type'] != 'taschengeld'
          ? () => showAccountEditSheet(
              context,
              controller: controller,
              accountId: _integer(account['id']),
              name: _string(account['name'], ''),
              loan: account['type'] == 'kredit',
              vehicle:
                  account['type'] == 'fahrzeug' ||
                  account['type'] == 'immobilie',
              assetKind: _string(account['type'], ''),
              assetDetails: account['asset_details'] is String
                  ? account['asset_details'] as String
                  : null,
              loanAssetId: account['loan_asset_id'] is int
                  ? account['loan_asset_id'] as int
                  : null,
              depreciationMilli: account['depreciation_milli'] is int
                  ? account['depreciation_milli'] as int
                  : null,
              overdraft:
                  account['type'] == 'giro' && controller.canEditOverdraft,
              everydayOverrideCents: _overdraftValue(
                account,
                'everyday_override_cents',
              ),
              forecastWarn: switch (account['overdraft']) {
                {'warn': false} => false,
                _ => true,
              },
            )
          : null,
      onOverdraft: account['type'] == 'giro' && controller.canEditOverdraft
          ? () => showOverdraftSheet(
              context,
              controller: controller,
              accountId: _integer(account['id']),
              limitCents: _overdraftValue(account, 'limit_cents'),
              rateMilli: _overdraftValue(account, 'rate_milli'),
              limitSource: switch (account['overdraft']) {
                {'limit_source': final String source} => source,
                _ => null,
              },
            )
          : null,
    );

    int? groupTotal(List<Map<String, dynamic>> items) {
      final balances = items.where(
        (a) => a['balance_known'] == true && !_isPocket(a),
      );
      return balances.isEmpty
          ? null
          : balances.fold<int>(
              0,
              (total, a) => total + _integer(a['balance_cents']),
            );
    }

    final groups = <_Group>[
      for (final entry in byGroup.entries)
        if (entry.value.isNotEmpty)
          _Group(
            key: entry.key,
            title: titles[entry.key]!,
            accounts: entry.value,
            totalCents: groupTotal(entry.value),
          ),
    ];
    final showLoans =
        controller.canListLoans && !controller.isReadOnly && data != null;
    final hasLoanGroup = groups.any((g) => g.key == 'kredite');
    void openLoans() => Navigator.of(context).push<void>(
      MaterialPageRoute(builder: (_) => LoansPage(controller: controller)),
    );

    final selected = groupKey == null
        ? null
        : groups.where((g) => g.key == groupKey).firstOrNull;

    // Die Seite hinter einer Kachel: nur die Konten dieser Gruppe.
    if (groupKey != null) {
      final group = selected;
      return RefreshIndicator(
        onRefresh: controller.loadFinancialData,
        child: ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
          children: [
            if (group == null)
              const QuietMessage('In dieser Gruppe ist kein Konto mehr.')
            else ...[
              if (group.totalCents != null) ...[
                HeroCard(
                  label: 'Summe',
                  amount: formatEuro(group.totalCents! / 100),
                  tint: _groupTints[group.key] ?? KlarTint.slate,
                  size: 36,
                ),
                const SizedBox(height: 18),
              ],
              if (showLoans && group.key == 'kredite')
                Padding(
                  padding: const EdgeInsets.only(bottom: 10),
                  child: LinkTile(
                    icon: Icons.account_balance_rounded,
                    title: 'Tilgungspläne',
                    subtitle: _loansSubtitle(group.accounts),
                    onTap: openLoans,
                  ),
                ),
              for (final account in group.accounts) panelFor(account),
            ],
          ],
        ),
      );
    }

    void openGroup(_Group group) => Navigator.of(context).push<void>(
      MaterialPageRoute(
        builder: (_) => Scaffold(
          appBar: AppBar(title: Text(group.title)),
          body: AnimatedBuilder(
            animation: controller,
            builder: (_, _) => ServerAccountsPage(
              controller: controller,
              statementPicker: statementPicker,
              groupKey: group.key,
            ),
          ),
        ),
      ),
    );

    return RefreshIndicator(
      onRefresh: controller.loadFinancialData,
      child: ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
        children: [
          // Ein Kind hat nur sein Taschengeld; Gruppen würden sich als 0,00 € lesen.
          HeroCard(
            label: controller.isReadOnly ? 'Dein Geld' : 'Nettovermögen',
            amount: formatEuro(total / 100),
            tint: KlarTint.teal,
          ),
          if (!controller.isReadOnly && accounts.isNotEmpty)
            ExpansionTile(
              tilePadding: EdgeInsets.zero,
              title: const Text('Zusammensetzung'),
              children: [
                for (final account in accounts)
                  ListTile(
                    dense: true,
                    contentPadding: EdgeInsets.zero,
                    title: Text(_string(account['name'], 'Konto')),
                    subtitle: Text(
                      _isPocket(account)
                          ? 'Taschengeld'
                          : account['in_net_worth'] == false
                          ? 'Ausgeschlossen'
                          : account['balance_known'] != true
                          ? 'Stand fehlt'
                          : _integer(account['balance_cents']) < 0
                          ? 'Abgezogen'
                          : 'Berücksichtigt',
                    ),
                    trailing: Text(
                      account['balance_known'] == true
                          ? formatEuro(_integer(account['balance_cents']) / 100)
                          : '–',
                    ),
                  ),
              ],
            ),
          if (split) ...[
            const SizedBox(height: 8),
            Text(scope, style: textTheme.bodySmall),
            for (final line in owed) Text(line, style: textTheme.bodySmall),
            if (controller.canShareExpenses)
              Container(
                margin: const EdgeInsets.only(top: 8),
                alignment: Alignment.centerLeft,
                child: SoftButton(
                  icon: Icons.people_outline_rounded,
                  label: 'Geteilte Ausgaben und Ausgleich',
                  tint: KlarTint.sky,
                  onPressed: () => Navigator.of(context).push<void>(
                    MaterialPageRoute(
                      builder: (_) => HouseholdPage(controller: controller),
                    ),
                  ),
                ),
              ),
          ],
          if (controller.canImportStatements ||
              controller.canManageAccounts ||
              controller.canShowChanges) ...[
            const SizedBox(height: 12),
            // Kleine Knöpfe: Die Kacheln darunter sind der Inhalt der Seite.
            Wrap(
              spacing: 8,
              runSpacing: 8,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                if (controller.canImportStatements)
                  SoftButton(
                    onPressed: () => importStatement(
                      context,
                      controller,
                      picker: statementPicker,
                    ),
                    icon: Icons.upload_file_rounded,
                    label: 'Auszug importieren',
                    tint: KlarTint.teal,
                  ),
                if (controller.canManageAccounts)
                  Tooltip(
                    message: 'Konto anlegen',
                    child: SoftButton(
                      onPressed: () =>
                          showAccountEditSheet(context, controller: controller),
                      icon: Icons.add_rounded,
                      label: 'Konto',
                      tint: KlarTint.blue,
                    ),
                  ),
                // Selten gebraucht: hinter drei Punkten statt als eigene Zeile.
                if (controller.canShowChanges)
                  PopupMenuButton<String>(
                    tooltip: 'Weitere Aktionen',
                    icon: const Icon(Icons.more_horiz_rounded),
                    onSelected: (_) => Navigator.of(context).push<void>(
                      MaterialPageRoute(
                        builder: (_) => ChangesPage(controller: controller),
                      ),
                    ),
                    itemBuilder: (_) => const [
                      PopupMenuItem(
                        value: 'changes',
                        child: Text('Wer hat was geändert?'),
                      ),
                    ],
                  ),
              ],
            ),
          ],
          const SizedBox(height: 16),
          if (controller.financeLoading && data == null)
            const Center(child: CircularProgressIndicator())
          else if (data == null)
            _LoadError(
              message: controller.financeError,
              onRetry: controller.loadFinancialData,
            )
          else if (controller.isReadOnly)
            if (accounts.isEmpty)
              const QuietMessage('Der Server liefert noch keine Konten.')
            else
              for (final account in accounts) panelFor(account)
          else ...[
            if (accounts.isEmpty)
              const QuietMessage('Der Server liefert noch keine Konten.'),
            if (groups.isNotEmpty) ...[
              Align(
                alignment: Alignment.centerLeft,
                child: SegmentedButton<bool>(
                  segments: const [
                    ButtonSegment(value: false, label: Text('Kacheln')),
                    ButtonSegment(value: true, label: Text('Liste')),
                  ],
                  selected: {asList},
                  onSelectionChanged: (value) =>
                      AppAppearance.set(accountList: value.single),
                ),
              ),
              const SizedBox(height: 12),
            ],
            if (asList)
              for (final group in groups) ...[
                Padding(
                  padding: const EdgeInsets.only(bottom: 6),
                  child: Text(group.title, style: textTheme.titleMedium),
                ),
                for (final account in group.accounts) panelFor(account),
              ]
            else
              // Eine Kachel je Gruppe mit ihrer Summe; ein Tipp öffnet die Konten.
              TileGrid(
                children: [
                  for (final group in groups)
                    KlarTile(
                      key: ValueKey('kontengruppe-${group.key}'),
                      icon: _groupIcons[group.key] ?? Icons.folder_outlined,
                      tint: _groupTints[group.key] ?? KlarTint.slate,
                      title: group.title,
                      value: group.totalCents == null
                          ? null
                          : formatEuro(group.totalCents! / 100),
                      subtitle: group.accounts.length == 1
                          ? '1 Konto'
                          : '${group.accounts.length} Konten',
                      warn: (group.totalCents ?? 0) < 0,
                      onTap: () => openGroup(group),
                    ),
                  if (controller.canShowPaypalCredit &&
                      accounts.any((account) => account['type'] == 'paypal'))
                    KlarTile(
                      icon: Icons.schedule_rounded,
                      tint: KlarTint.blue,
                      title: 'PayPal später bezahlen',
                      subtitle: 'Offene Käufe und Raten',
                      onTap: () => Navigator.of(context).push<void>(
                        MaterialPageRoute(
                          builder: (_) =>
                              PaypalCreditPage(controller: controller),
                        ),
                      ),
                    ),
                  // Ohne Kredit-Gruppe der Weg, einen Kredit anzulegen; sonst steht
                  // der Tilgungsplan in der Gruppe „Kredite“.
                  if (showLoans && !hasLoanGroup)
                    KlarTile(
                      icon: Icons.account_balance_rounded,
                      tint: KlarTint.pink,
                      title: 'Kredite',
                      subtitle: 'Restschuld, Rate und Laufzeit im Blick',
                      onTap: openLoans,
                    ),
                ],
              ),
          ],
          const SizedBox(height: 22),
          if (controller.canShowNetWorthHistory && data != null)
            NetWorthTrend(
              controller: controller,
              key: ValueKey(
                Object.hashAll(
                  known.map(
                    (account) => (account['id'], account['balance_cents']),
                  ),
                ),
              ),
            ),
          if (controller.financeError != null && data != null) ...[
            const SizedBox(height: 8),
            Text(
              controller.financeError!,
              style: textTheme.bodySmall?.copyWith(color: klar.warn),
            ),
          ],
          const SizedBox(height: 10),
          // Wer Konten in der App verwaltet, braucht die Erklärung nicht mehr.
          if (!controller.isReadOnly && !controller.canManageAccounts)
            Text(
              controller.canEditAccountValues
                  ? _valuesInApp
                  : _valuesInHomeAssistant,
              style: textTheme.bodySmall,
            ),
        ],
      ),
    );
  }
}

int? _overdraftValue(Map<String, dynamic> account, String key) {
  final overdraft = account['overdraft'];
  return overdraft is Map && overdraft[key] is int
      ? overdraft[key] as int
      : null;
}

/// Dispo eines Girokontos in der Zeile: was noch geht und was das Minus kostet.
String? overdraftLine(Object? overdraft) {
  if (overdraft is! Map) return null;
  final limit = overdraft['limit_cents'];
  final used = overdraft['used_cents'] is int
      ? overdraft['used_cents'] as int
      : 0;
  final over = overdraft['over_cents'] is int
      ? overdraft['over_cents'] as int
      : 0;
  final available = overdraft['available_cents'];
  final interest = overdraft['interest_month_cents'];
  if (limit is! int && used <= 0) return null;
  return [
    if (over > 0)
      '${formatEuro(over / 100)} über dem Dispo'
    else if (available is int)
      'noch ${formatEuro(available / 100)} verfügbar'
    else
      'im Dispo',
    if (used > 0 && interest is int && interest > 0)
      'ca. ${formatEuro(interest / 100)} Zinsen im Monat'
    else if (used > 0 && overdraft['rate_milli'] == null)
      'Dispozins fehlt',
  ].join(' · ');
}

/// Was der Tilgungsplan-Eintrag in der Gruppe „Kredite“ verrät. Die Summe steht
/// schon über der Gruppe; zur Gruppe zählt auch eine Kreditkarte im Minus, die
/// keinen Tilgungsplan hat. Darum keine eigene Zahl, die sich mit der Gruppe beißt.
String _loansSubtitle(List<Map<String, dynamic>> accounts) {
  final loans = accounts.where((a) => a['type'] == 'kredit').length;
  if (loans == 0) return 'Kredit anlegen: Restschuld, Rate und Laufzeit';
  if (loans == accounts.length) return 'Restschuld, Rate und Laufzeit';
  return loans == 1
      ? 'Restschuld, Rate und Laufzeit des Kredits'
      : 'Restschuld, Rate und Laufzeit der $loans Kredite';
}

/// Ein Kredit öffnet seinen Tilgungsplan, ein Depot seine Positionen, eine Geldanlage
/// das Formular für ihren Wert.
VoidCallback? _accountTap(
  BuildContext context,
  MobileConnectionController controller,
  Map<String, dynamic> account,
) {
  final id = _integer(account['id']);
  final loan = account['type'] == 'kredit';
  final editable =
      controller.canEditAccountValues && account['value_editable'] == true;
  void editValue() => showAccountValueSheet(
    context,
    controller: controller,
    accountId: id,
    name: _string(account['name'], loan ? 'Kredit' : 'Konto'),
    loan: loan,
    currentCents: account['balance_known'] == true
        ? _integer(account['balance_cents'])
        : null,
  );
  if (loan && controller.canShowLoans) {
    return () => showLoanSheet(
      context,
      controller: controller,
      accountId: id,
      name: _string(account['name'], 'Kredit'),
      onEditValue: editable ? editValue : null,
    );
  }
  if (account['type'] == 'giro' &&
      account['in_forecast'] == true &&
      account['balance_known'] == true &&
      controller.canShowAccountForecast) {
    return () =>
        showAccountForecastPage(context, controller: controller, accountId: id);
  }
  if ((account['type'] == 'depot' || account['type'] == 'vl') &&
      controller.canShowHoldings) {
    return () => showHoldingsPage(
      context,
      controller: controller,
      accountId: id,
      name: _string(account['name'], 'Depot'),
      onEditValue: editable ? editValue : null,
    );
  }
  return editable ? editValue : null;
}

const _valuesInApp =
    'Konten legst du in der Kassensturz-Weboberfläche an. Tipp auf ein Depot '
    'für seine Positionen, auf Festgeld, Immobilie, Fahrzeug oder Kredit, um '
    'den heutigen Wert einzutragen. '
    'Umsätze von Hand gehen nur auf Konten ohne Bankabruf; ein Konto für '
    'Bargeld legt die App über das Plus selbst an.';
const _valuesInHomeAssistant =
    'Konten legst du in der Kassensturz-Weboberfläche an, dort trägst du '
    'auch Werte für Depot, Festgeld, Immobilie und Kredit ein. Umsätze von '
    'Hand gehen nur auf Konten ohne Bankabruf; ein Konto für Bargeld legt '
    'die App über das Plus selbst an.';

/// Konten einer Gruppe des Vermögens.
class _Group {
  const _Group({
    required this.key,
    required this.title,
    required this.accounts,
    this.totalCents,
  });

  final String key;
  final String title;
  final List<Map<String, dynamic>> accounts;

  /// Summe der Konten mit bekanntem Stand; null, wenn sie nicht zählt.
  final int? totalCents;
}

class _AccountPanel extends StatelessWidget {
  const _AccountPanel({
    required this.account,
    required this.controller,
    this.showOwnership = false,
    this.onTap,
    this.onEdit,
    this.onOverdraft,
  });

  /// Öffnet Umbenennen, Zins und Rate, Ausblenden; null, wenn das nicht geht.
  final VoidCallback? onEdit;

  /// Öffnet Rahmen und Zins des Dispos; nur bei einem Girokonto.
  final VoidCallback? onOverdraft;

  final Map<String, dynamic> account;
  final MobileConnectionController controller;

  /// Öffnet mehr zum Konto, bei einem Kredit seinen Tilgungsplan.
  final VoidCallback? onTap;

  /// Nur mit einem Haushalt: sagen, ob das Konto privat oder gemeinsam ist.
  final bool showOwnership;

  /// Ein Stand von heute oder gestern braucht kein Datum in der Zeile.
  static bool _isFresh(String isoDate) {
    final day = DateTime.tryParse(isoDate);
    return day != null && DateTime.now().difference(day).inDays < 2;
  }

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    final balance = _integer(account['balance_cents']);
    final known = account['balance_known'] == true;
    final date = _string(account['balance_date'], '');
    final type = _string(account['type'], '');
    final previous = account['previous_value_cents'];
    final previousDate = _string(account['previous_value_date'], '');
    final due = _string(account['matures_on'], '');
    final change = previous is int && previousDate.isNotEmpty;
    // Bei Depot, Festgeld und Kredit sagt die Veränderung schon, wie alt der
    // Wert ist; das Laufzeitende eines Kredits steht in seinem Tilgungsplan.
    final detail = [
      _typeLabels[type] ?? 'Konto',
      if (showOwnership) _ownershipLabel(account['ownership']),
      if (account['in_net_worth'] == false && !_isPocket(account))
        'Außerhalb des Vermögens',
      if (date.isNotEmpty && !_isFresh(date) && !change)
        'Stand ${formatShortDate(date)}',
      if (change)
        '${formatSignedEuro((balance - previous) / 100)} seit '
            '${formatShortDate(previousDate)}',
      if (due.isNotEmpty && type != 'kredit')
        'fällig am ${formatShortDate(due)}',
      if (overdraftLine(account['overdraft']) case final String line) line,
      if (account['depreciation_milli'] case final int loss when loss > 0)
        'verliert ${formatPercentMilli(loss)} % im Jahr',
      if (account['depreciation_milli'] case final int gain when gain < 0)
        'gewinnt ${formatPercentMilli(-gain)} % im Jahr',
      if (!known)
        type == 'kredit'
            ? 'Restschuld fehlt'
            : _valueTypes.contains(type)
            ? 'Wert fehlt'
            : 'Saldo nicht bestätigt',
    ].join(' · ');

    final panel = OutlinedPanel(
      child: Row(
        children: [
          AccountAvatar(controller: controller, account: account),
          const SizedBox(width: 9),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  _string(account['name'], 'Konto'),
                  style: textTheme.titleMedium,
                ),
                const SizedBox(height: 3),
                Text(detail, style: textTheme.bodySmall),
                if (onOverdraft != null)
                  TextButton(
                    onPressed: onOverdraft,
                    style: TextButton.styleFrom(
                      padding: const EdgeInsets.symmetric(vertical: 6),
                      minimumSize: Size.zero,
                      tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                    ),
                    child: Text(
                      _overdraftValue(account, 'limit_cents') == null
                          ? 'Dispo eintragen'
                          : 'Dispo ändern',
                    ),
                  ),
              ],
            ),
          ),
          const SizedBox(width: 10),
          Text(
            known ? formatEuro(balance / 100) : '–',
            style: textTheme.titleMedium?.copyWith(
              color: balance < 0 ? klar.warn : klar.ink,
            ),
          ),
          if (onTap != null) ...[
            const SizedBox(width: 4),
            Icon(Icons.chevron_right_rounded, color: klar.mutedInk),
          ],
          if (onEdit != null)
            IconButton(
              tooltip: 'Konto bearbeiten',
              visualDensity: VisualDensity.compact,
              onPressed: onEdit,
              icon: Icon(Icons.more_vert_rounded, color: klar.mutedInk),
            ),
        ],
      ),
    );
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: onTap == null
          ? panel
          : InkWell(
              onTap: onTap,
              borderRadius: BorderRadius.circular(14),
              child: panel,
            ),
    );
  }
}

/// Budgets des laufenden Monats, wie der Server sie meldet.
class ServerBudgetPage extends StatelessWidget {
  const ServerBudgetPage({required this.controller, super.key});

  final MobileConnectionController controller;

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final data = controller.overviewData;
    final budgets = _maps(data?['budgets']);
    // Mit einem Haushalt sind das die gemeinsamen Budgets; die eigenen der Person
    // zählen nur die eigenen Konten und kommen getrennt.
    final ownBudgets = _maps(data?['own_budgets']);
    final household = data?['household'];
    final split = household is Map && household['private_accounts'] == true;
    final textTheme = Theme.of(context).textTheme;
    final totalLimit = budgets.fold<int>(
      0,
      (sum, item) => sum + _integer(item['limit_cents']),
    );
    final totalSpent = budgets.fold<int>(
      0,
      (sum, item) => sum + _integer(item['spent_cents']),
    );
    final remaining = totalLimit - totalSpent;
    final plan = data?['budget_plan'];
    final overPlanned = plan is Map ? _integer(plan['over_cents']) : 0;
    final regular = plan is Map && plan['regular'] == true;
    // Was sonst zur Planung gehört, als Kacheln statt einer Reihe Knöpfe.
    final tools = <Widget>[
      if (controller.canShowProjects && !controller.isReadOnly)
        KlarTile(
          icon: Icons.folder_open_rounded,
          tint: KlarTint.yellow,
          title: 'Projekte',
          subtitle: 'Urlaub, Umbau und Co.',
          onTap: () => Navigator.of(context).push<void>(
            MaterialPageRoute(
              builder: (_) => ProjectsPage(controller: controller),
            ),
          ),
        ),
      if (controller.canSuggestBudgets && controller.canEditBudgets)
        KlarTile(
          icon: Icons.auto_graph_rounded,
          tint: KlarTint.violet,
          title: 'Budgets vorschlagen',
          subtitle: 'Aus deinen bisherigen Ausgaben',
          onTap: () => Navigator.of(context).push<void>(
            MaterialPageRoute(
              builder: (_) => BudgetSuggestionsPage(controller: controller),
            ),
          ),
        ),
    ];

    return RefreshIndicator(
      onRefresh: controller.loadFinancialData,
      child: ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
        children: [
          HeroCard(
            label: remaining < 0
                ? 'Über dem Budget'
                : 'Von den Budgets noch übrig',
            amount: formatEuro(remaining.abs() / 100),
            note:
                'Ausgegeben: ${formatEuro(totalSpent / 100)} '
                'von ${formatEuro(totalLimit / 100)}',
            progress: totalLimit <= 0
                ? 0.0
                : (totalSpent / totalLimit).clamp(0.0, 1.0).toDouble(),
            over: remaining < 0,
            tint: KlarTint.violet,
          ),
          if (overPlanned > 0 && plan is Map) ...[
            const SizedBox(height: 12),
            Text(
              'Zusammen ${formatEuro(_integer(plan['planned_cents']) / 100)} '
              'verplant, ${regular ? 'regelmäßig' : 'in dieser Periode'} '
              'kommen ${formatEuro(_integer(plan['income_cents']) / 100)} rein – '
              '${formatEuro(overPlanned / 100)} mehr als das Einkommen. '
              'Festbeträge prüfen oder automatisch aufteilen.',
              style: textTheme.bodySmall?.copyWith(color: klar.warn),
            ),
          ],
          const SizedBox(height: 24),
          if (controller.financeLoading && data == null)
            const Center(child: CircularProgressIndicator())
          else if (data == null)
            _LoadError(
              message: controller.financeError,
              onRetry: controller.loadFinancialData,
            )
          else ...[
            SectionTitle(
              'Budgets',
              action: controller.canEditBudgets ? 'Anlegen' : null,
              onAction: controller.canEditBudgets
                  ? () => showBudgetEditor(context, controller: controller)
                  : null,
            ),
            const SizedBox(height: 10),
          ],
          if (data != null && budgets.isEmpty)
            const QuietMessage('Noch keine Budgets.')
          else if (data != null)
            // Jedes Budget eine Kachel mit Ring: auf einen Blick, was drüber ist.
            TileGrid(
              children: [
                for (final budget in budgets)
                  _BudgetTile(
                    budget: budget,
                    tint: _budgetTint(controller, budget),
                    onTap: () => _openBudget(
                      context,
                      controller,
                      budget,
                      controller.canEditBudgets
                          ? () => showBudgetEditor(
                              context,
                              controller: controller,
                              categoryId: _integer(budget['category_id']),
                              categoryName: _string(budget['name'], ''),
                              limitCents: _integer(budget['limit_cents']),
                              brake: budget['brake'] as bool?,
                              shareBp: budget['share_bp'] as int?,
                            )
                          : null,
                    ),
                  ),
              ],
            ),
          if (data != null && controller.canUseBudgetStrategy) ...[
            const SizedBox(height: 12),
            OutlinedButton.icon(
              onPressed: () =>
                  showStrategySheet(context, controller: controller),
              icon: const Icon(Icons.auto_awesome_outlined),
              label: const Text('Automatisch aufteilen (50/30/20 …)'),
            ),
          ],
          if (data != null && tools.isNotEmpty) ...[
            const SizedBox(height: 22),
            const SectionTitle('Auch hier'),
            const SizedBox(height: 10),
            TileGrid(children: tools),
          ],
          if (split && controller.canEditOwnBudgets && data != null) ...[
            const SizedBox(height: 22),
            SectionTitle(
              'Nur für dich',
              action: 'Anlegen',
              onAction: () =>
                  showBudgetEditor(context, controller: controller, own: true),
            ),
            const SizedBox(height: 4),
            Text(
              'Diese Budgets zählen nur Ausgaben von deinen eigenen Konten.',
              style: textTheme.bodySmall,
            ),
            const SizedBox(height: 10),
            TileGrid(
              children: [
                for (final budget in ownBudgets)
                  _BudgetTile(
                    budget: budget,
                    tint: _budgetTint(controller, budget),
                    onTap: () => _openBudget(
                      context,
                      controller,
                      budget,
                      () => showBudgetEditor(
                        context,
                        controller: controller,
                        categoryId: _integer(budget['category_id']),
                        categoryName: _string(budget['name'], ''),
                        limitCents: _integer(budget['limit_cents']),
                        brake: budget['brake'] as bool?,
                        own: true,
                      ),
                    ),
                  ),
              ],
            ),
          ],
          if (controller.financeError != null && data != null) ...[
            const SizedBox(height: 8),
            Text(
              controller.financeError!,
              style: textTheme.bodySmall?.copyWith(color: klar.warn),
            ),
          ],
          const SizedBox(height: 6),
          Text(_budgetHint(controller), style: textTheme.bodySmall),
          ..._savingsSections(context, data, controller),
        ],
      ),
    );
  }
}

/// Ein Tipp auf ein Budget zeigt, wofür das Geld in diesem Monat ging; ändern
/// lässt es sich von dort oben rechts.
void _openBudget(
  BuildContext context,
  MobileConnectionController controller,
  Map<String, dynamic> budget,
  VoidCallback? edit,
) {
  final id = budget['category_id'];
  if (id is! int) {
    edit?.call();
    return;
  }
  final now = DateTime.now();
  Navigator.of(context).push<void>(
    MaterialPageRoute(
      builder: (_) => CategoryTransactionsPage(
        controller: controller,
        categoryId: id,
        name: _string(budget['name'], 'Budget'),
        month: '${now.year}-${now.month.toString().padLeft(2, '0')}',
        cents: _integer(budget['spent_cents']),
        onEditBudget: edit,
      ),
    ),
  );
}

KlarTint _budgetTint(
  MobileConnectionController controller,
  Map<String, dynamic> budget,
) => controller
    .lookOfCategory(
      id: budget['category_id'] is int ? budget['category_id'] as int : null,
      name: budget['name']?.toString(),
    )
    .tint;

class _BudgetTile extends StatelessWidget {
  const _BudgetTile({required this.budget, required this.tint, this.onTap});

  /// Die Farbe der Kategorie, wie in den Umsätzen.
  final KlarTint tint;

  final Map<String, dynamic> budget;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final limit = _integer(budget['limit_cents']);
    final spent = _integer(budget['spent_cents']);
    final left = _integer(budget['remaining_cents']);
    final over = spent > limit || _string(budget['state'], 'ok') == 'over';
    final share = _shareText(budget);
    return KlarTile(
      badge: UsageRing(
        ratio: limit <= 0 ? (spent > 0 ? 1.0 : 0.0) : spent / limit,
        tint: tint,
      ),
      tint: tint,
      title: _string(budget['name'], 'Budget'),
      value: over
          ? '${formatEuro(left.abs() / 100)} drüber'
          : 'noch ${formatEuro(left / 100)}',
      subtitle: share == null
          ? '${formatEuro(spent / 100)} von ${formatEuro(limit / 100)}'
          : '${formatEuro(spent / 100)} von ${formatEuro(limit / 100)} · $share',
      warn: over,
      onTap: onTap,
    );
  }
}

/// „30 % von 2.500 €“ für ein Budget als Anteil am Einkommen, sonst null.
String? _shareText(Map<String, dynamic> budget) {
  final shareBp = budget['share_bp'];
  if (budget['basis'] != 'share' || shareBp is! int) return null;
  final percent = (shareBp / 100)
      .toStringAsFixed(2)
      .replaceAll('.', ',')
      .replaceFirst(RegExp(r',?0+$'), '');
  final hint = budget['hint'];
  if (hint is String && hint.isNotEmpty) return '$percent % – $hint';
  final income = formatEuro(_integer(budget['income_cents']) / 100);
  final estimated = budget['estimated'] == true ? ' (geschätzt)' : '';
  return '$percent % von $income$estimated';
}

class _LoadError extends StatelessWidget {
  const _LoadError({required this.message, required this.onRetry});

  final String? message;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) => Center(
    child: Padding(
      padding: const EdgeInsets.all(24),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          const Icon(Icons.cloud_off_outlined, size: 32),
          const SizedBox(height: 10),
          const Text('Serverdaten konnten nicht geladen werden.'),
          if (message != null) Text(message!, textAlign: TextAlign.center),
          const SizedBox(height: 10),
          OutlinedButton.icon(
            onPressed: onRetry,
            icon: const Icon(Icons.refresh),
            label: const Text('Erneut versuchen'),
          ),
        ],
      ),
    ),
  );
}

const _typeLabels = {
  'giro': 'Girokonto',
  'tagesgeld': 'Tagesgeld',
  'sparkonto': 'Sparkonto',
  'festgeld': 'Festgeld',
  'vl': 'VL / Bausparen',
  'depot': 'Depot',
  'immobilie': 'Immobilie',
  'fahrzeug': 'Fahrzeug',
  'kredit': 'Kredit',
  'kreditkarte': 'Kreditkarte',
  'paypal': 'PayPal',
  'taschengeld': 'Taschengeld',
  'sonstiges': 'Sonstiges',
};

/// Das Taschengeldkonto eines Kindes, wie ein Erwachsener es sieht.
bool _isPocket(Map<String, dynamic> item) => item['ownership'] == 'child';

String _ownershipLabel(dynamic ownership) => switch (ownership) {
  'mine' => 'nur für dich',
  'child' => 'für ein Kind',
  _ => 'gemeinsam',
};

const _valueTypes = {
  'depot',
  'festgeld',
  'vl',
  'immobilie',
  'fahrzeug',
  'kredit',
};

/// Symbol je Kachel einer Gruppe.
const _groupIcons = {
  'alltag': Icons.account_balance_wallet_outlined,
  'ruecklagen': Icons.savings_outlined,
  'depots': Icons.show_chart_rounded,
  'immobilien': Icons.home_work_outlined,
  'sachwerte': Icons.directions_car_outlined,
  'kredite': Icons.account_balance_rounded,
  'taschengeld': Icons.child_care_outlined,
};

/// Farbe je Gruppe, auf der Kachel und auf ihrer Seite.
const _groupTints = {
  'alltag': KlarTint.blue,
  'ruecklagen': KlarTint.green,
  'depots': KlarTint.violet,
  'immobilien': KlarTint.sky,
  'sachwerte': KlarTint.yellow,
  'kredite': KlarTint.pink,
  'taschengeld': KlarTint.yellow,
};

/// Teile des Vermögens, in der Reihenfolge, in der sie gezeigt werden.
const _groupLabels = {
  'alltag': 'Alltag',
  'ruecklagen': 'Rücklagen',
  'depots': 'Depots',
  'immobilien': 'Immobilien',
  'sachwerte': 'Sachwerte',
  'kredite': 'Kredite',
};

List<Map<String, dynamic>> _maps(dynamic value) {
  if (value is! List) return const [];
  return value.whereType<Map>().map(Map<String, dynamic>.from).toList();
}

int _integer(dynamic value) => value is int ? value : 0;

/// Eine Zeile je anderer Person: positive Cent heißen, sie schuldet dieser Person etwas.
String _owedLine(Map<String, dynamic> item) {
  final name = _string(item['person'], 'Jemand');
  final cents = _integer(item['cents']);
  final amount = formatEuro(cents.abs() / 100);
  return cents > 0
      ? '$name schuldet dir $amount.'
      : 'Du schuldest $name $amount.';
}

String _string(dynamic value, String fallback) =>
    value is String && value.isNotEmpty ? value : fallback;

/// Sparziele und die Rücklage für seltene Kosten, soweit der Server sie sendet.
/// Beide werden in der Kassensturz-Weboberfläche gepflegt.
List<Widget> _savingsSections(
  BuildContext context,
  Map<String, dynamic>? data,
  MobileConnectionController controller,
) {
  final textTheme = Theme.of(context).textTheme;
  final goals = _maps(data?['goals']);
  final forecast = data?['forecast'];
  final reserve = forecast is Map ? forecast['reserve'] : null;
  final items = reserve is Map
      ? _maps(reserve['items'])
      : const <Map<String, dynamic>>[];

  return [
    if (goals.isNotEmpty || controller.canManage) ...[
      const SizedBox(height: 28),
      SectionTitle(
        'Sparziele',
        action: controller.canManage ? 'Anlegen' : null,
        onAction: controller.canManage
            ? () => showGoalSheet(context, controller)
            : null,
      ),
      const SizedBox(height: 10),
      if (goals.isEmpty)
        Text('Noch kein Sparziel.', style: textTheme.bodySmall),
      for (final goal in goals)
        _GoalBlock(
          goal: goal,
          onTap: controller.canManage
              ? () => showGoalSheet(context, controller, goal: goal)
              : null,
        ),
    ],
    if (reserve is Map && items.isNotEmpty) ...[
      const SizedBox(height: 22),
      const SectionTitle('Jahreskosten'),
      const SizedBox(height: 6),
      Text(
        'Dafür solltest du heute '
        '${formatEuro(_integer(reserve['reserved_cents']) / 100)} '
        'zurückgelegt haben, das sind '
        '${formatEuro(_integer(reserve['monthly_cents']) / 100)} im Monat.'
        '${reserve['deducted'] == true ? ' Der Betrag ist von „frei verfügbar“ abgezogen.' : ''}',
        style: textTheme.bodySmall,
      ),
      const SizedBox(height: 4),
      for (final item in items)
        EntryRow(
          title: _string(item['name'], 'Vertrag'),
          detail:
              '${_string(item['interval'], '')} · nächste Zahlung '
              '${formatShortDate(_string(item['next_due'], ''))}',
          amount: formatEuro(_integer(item['amount_cents']) / 100),
        ),
    ],
  ];
}

class _GoalBlock extends StatelessWidget {
  const _GoalBlock({required this.goal, this.onTap});

  final Map<String, dynamic> goal;

  /// Öffnet das Formular zum Ändern; null, wenn dieses Handy das nicht darf.
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final saved = _integer(goal['saved_cents']);
    final target = _integer(goal['target_cents']);
    final rest = _integer(goal['rest_cents']);
    final monthly = goal['monthly_cents'];
    final due = _string(goal['due_date'], '');
    final status = goal['status'];
    final progress = goal['progress'];
    final detail = status == 'done'
        ? 'Erreicht'
        : status == 'late'
        ? 'Ziel war ${formatShortDate(due)}, es fehlen '
              '${formatEuro(rest / 100)}'
        : monthly is int && due.isNotEmpty
        ? '${formatEuro(monthly / 100)} im Monat bis ${formatShortDate(due)}'
        : 'Es fehlen ${formatEuro(rest / 100)}';
    // Mit einem Haushalt kann ein Ziel dieser Person allein gehören.
    final own = goal['ownership'] == 'mine';
    final note = own ? '$detail · nur für dich' : detail;

    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: Material(
        color: KlarTint.green.of(context).soft,
        borderRadius: BorderRadius.circular(16),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: onTap,
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: _goalBody(textTheme, saved, target, progress, note),
          ),
        ),
      ),
    );
  }

  Widget _goalBody(
    TextTheme textTheme,
    int saved,
    int target,
    Object? progress,
    String note,
  ) {
    return Padding(
      padding: EdgeInsets.zero,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  _string(goal['name'], 'Sparziel'),
                  style: textTheme.titleSmall,
                  overflow: TextOverflow.ellipsis,
                ),
              ),
              Text(
                '${formatEuro(saved / 100)} von ${formatEuro(target / 100)}',
                style: textTheme.bodySmall,
              ),
            ],
          ),
          const SizedBox(height: 8),
          ThickBar(
            value: progress is num ? progress.toDouble() : 0,
            tint: KlarTint.green,
          ),
          const SizedBox(height: 6),
          Text(note, style: textTheme.bodySmall),
        ],
      ),
    );
  }
}

/// Was die Zeile unter den Budgets sagt, je nachdem, was dieses Handy darf.
String _budgetHint(MobileConnectionController controller) {
  if (controller.canEditBudgets) {
    return 'Tippe auf ein Budget, um es zu ändern oder zu entfernen.';
  }
  if (controller.isReadOnly) {
    return 'Budgets legen die Erwachsenen im Haushalt fest.';
  }
  return 'Budgets änderst du in der Kassensturz-Weboberfläche. Ab Server '
      '0.3.9 geht das auch hier.';
}
