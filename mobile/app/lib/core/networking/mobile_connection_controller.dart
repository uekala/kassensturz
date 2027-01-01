import 'dart:async';

import 'package:flutter/foundation.dart';

import 'mobile_api_client.dart';
import 'mobile_error_messages.dart';
import 'mobile_models.dart';
import 'mobile_session.dart';
import 'mobile_session_store.dart';
import 'rewards.dart';

/// Was die App gerade über ihre Verbindung zum Kassensturz-Server weiß.
enum ServerLinkState { notPaired, connected, unreachable }

class MobileConnectionController extends ChangeNotifier {
  MobileConnectionController({
    required MobileApiClient apiClient,
    Duration readRetryDelay = const Duration(seconds: 1),
    Duration syncPollInterval = const Duration(seconds: 3),
    DateTime Function()? clock,
  }) : _apiClient = apiClient,
       _readRetryDelay = readRetryDelay,
       _syncPollInterval = syncPollInterval,
       _clock = clock ?? DateTime.now;

  factory MobileConnectionController.preview() {
    return MobileConnectionController(
      apiClient: MobileApiClient(sessionStore: InMemoryMobileSessionStore()),
    );
  }

  static const writeCapability = 'transactions.write';
  static const searchCapability = 'transactions.search';
  static const statsCapability = 'stats';
  static const budgetCapability = 'budgets.write';
  static const strategyCapability = 'budgets.strategy';
  static const ownBudgetCapability = 'budgets.own';
  static const contractCapability = 'contracts.write';
  static const incomeCapability = 'incomes';
  static const incomeHistoryCapability = 'incomes.history';
  static const planningHistoryCapability = 'planning.history';
  static const affordCapability = 'afford';
  static const taxCapability = 'tax';
  static const receiptsCapability = 'receipts';
  static const sharingCapability = 'household.sharing';
  static const warrantyCapability = 'warranty';
  static const accountsCapability = 'accounts.write';
  static const syncCapability = 'sync';
  static const triageCapability = 'triage';
  static const newsCapability = 'news';
  static const netWorthCapability = 'networth';
  static const papersCapability = 'papers';
  static const suggestCapability = 'budgets.suggest';
  static const plansCapability = 'plans';
  static const projectsCapability = 'projects';
  static const chargingCapability = 'charging';
  static const loansCapability = 'loans';
  static const loansListCapability = 'loans.list';
  static const loansLinkCapability = 'loans.link';
  static const overdraftCapability = 'accounts.overdraft';
  static const overdraftSearchCapability = 'accounts.overdraft.search';
  static const localCurrencyCapability = 'accounts.local_currency';
  static const accountForecastCapability = 'accounts.forecast';
  static const transfersCapability = 'transfers';
  static const changesCapability = 'changes';
  static const partsCapability = 'parts';
  static const bankRenewCapability = 'banks.renew';
  static const accountValueCapability = 'accounts.value';
  static const syncTanCapability = 'sync.tan';
  static const yearCapability = 'year';
  static const reportCapability = 'report';
  static const importCapability = 'import';
  static const accountsManageCapability = 'accounts.manage';
  static const manageCapability = 'manage';
  static const categoriesManageCapability = 'categories.manage';
  static const rewardsCapability = 'rewards';
  static const noticesCapability = 'notices';
  static const payeeCapability = 'payee';
  static const payeeGroupCapability = 'payee.group';
  static const scanCapability = 'receipts.scan';
  static const bulkCapability = 'transactions.bulk';
  static const triageAcceptCapability = 'triage.accept';
  static const rulesCapability = 'rules';
  static const splitCapability = 'transactions.split';
  static const driftCapability = 'accounts.drift';
  static const holdingsCapability = 'holdings';
  static const everydayCapability = 'everyday';
  static const hintsCapability = 'hints';
  static const plansEditCapability = 'plans.edit';
  static const resetCapability = 'transactions.reset';
  static const projectsManageCapability = 'projects.manage';
  static const chargingLinkCapability = 'charging.link';
  static const settingsCapability = 'settings';
  static const personsCapability = 'persons';
  static const calendarCapability = 'calendar';
  static const devicesCapability = 'devices';
  static const exportCapability = 'export';
  static const healthCheckCapability = 'health.check';
  static const taxSuggestionsCapability = 'tax.suggestions';
  static const exemptionCapability = 'exemption';
  static const vorabCapability = 'vorabpauschale';
  static const outlookCapability = 'outlook';
  static const debtPlanCapability = 'debt.plan';

  /// Fähigkeit eines Servers mit Wunschliste und Bedenkzeit.
  static const wishesCapability = 'wishes';

  /// Fähigkeit eines Servers, der nach jedem Kauf den Rest eines Budgets meldet.
  static const budgetBrakeCapability = 'budgets.brake';
  static const receiptItemsCapability = 'receipts.items';
  static const paypalCreditCapability = 'paypal.credit';
  static const contractsManageCapability = 'contracts.manage';
  static const upcomingEditCapability = 'upcoming.edit';
  static const contractsAssignCapability = 'contracts.assign';
  static const contractFromTransactionCapability = 'contracts.from_transaction';
  static const accountsDeleteCapability = 'accounts.delete';
  static const inboxCapability = 'inbox';
  static const importMappingCapability = 'import.mapping';
  static const finanzguruCapability = 'import.finanzguru';
  static const banksConnectCapability = 'banks.connect';
  static const payeeCategoryCapability = 'payee.category';

  final MobileApiClient _apiClient;
  final Duration _readRetryDelay;
  final Duration _syncPollInterval;
  ServerSyncStatus? _syncStatus;
  String? _answeredQid;
  int _triageTotal = 0;
  ServerNews? _news;
  int _triageExpenseCents = 0;
  bool _bankSyncRunning = false;
  final DateTime Function() _clock;

  MobileSession? _session;
  bool _isBusy = false;
  bool _isLoading = false;
  String? _errorMessage;
  String? _statusMessage;
  Map<String, dynamic>? _overview;
  Map<String, dynamic>? _transactionPage;
  bool _financeLoading = false;
  String? _financeError;
  bool _unreachable = false;
  DateTime? _lastSyncAt;
  Set<String> _capabilities = const {};
  String? _serverVersion;
  bool _readOnly = false;
  List<ServerAccount> _accounts = const [];
  List<ServerCategory> _categories = const [];
  List<ServerContract> _contracts = const [];
  bool _contractsLoading = false;
  String? _contractsError;
  int? _filterAccountId;
  int? _filterCategoryId;
  String _filterSearch = '';
  String? _filterKind;
  String? _filterMonth;
  String? _viewPart;
  String? _statsMonth;
  Map<String, dynamic>? _stats;
  bool _statsLoading = false;
  String? _statsError;
  bool _disposed = false;

  void _notifyIfMounted() {
    if (!_disposed) notifyListeners();
  }

  MobileSession? get session => _session;
  bool get isBusy => _isBusy;
  bool get isLoading => _isLoading;
  String? get errorMessage => _errorMessage;
  String? get statusMessage => _statusMessage;
  bool get isConnected => _session != null;

  /// „Heimnetz“ oder „Unterwegs“, sobald mit zwei Adressen eine geantwortet hat.
  String get activeAddressLabel {
    final internal = _session?.internalUrl;
    final active = _apiClient.addresses.active;
    if (internal == null || active == null) return '';
    return active == internal ? 'Heimnetz' : 'Unterwegs';
  }

  /// Trägt die interne Adresse im Heimnetz ein; leer entfernt sie.
  Future<bool> setInternalUrl(String value) async {
    _errorMessage = null;
    _statusMessage = null;
    try {
      _session = await _apiClient.setInternalUrl(value);
      _statusMessage = _session?.internalUrl == null
          ? 'Interne Adresse entfernt.'
          : 'Interne Adresse gespeichert.';
      _notifyIfMounted();
      await _synchronize();
      return true;
    } catch (error) {
      _errorMessage = describeMobileError(error);
      return false;
    } finally {
      _notifyIfMounted();
    }
  }

  Map<String, dynamic>? get overviewData => _overview;
  List<Map<String, dynamic>> get transactionItems {
    final items = _transactionPage?['items'];
    if (items is! List) return const [];
    return items.whereType<Map>().map(Map<String, dynamic>.from).toList();
  }

  int get transactionTotal => (_transactionPage?['total'] as int?) ?? 0;
  bool get financeLoading => _financeLoading;
  String? get financeError => _financeError;

  ServerLinkState get linkState {
    if (_session == null) return ServerLinkState.notPaired;
    return _unreachable
        ? ServerLinkState.unreachable
        : ServerLinkState.connected;
  }

  /// Zeitpunkt des letzten Aufrufs, der aktuelle Daten vom Server lieferte.
  DateTime? get lastSyncAt => _lastSyncAt;
  String? get serverVersion => _serverVersion;

  /// True, wenn der Server je Umsatz eine Steuerart speichert.
  bool get canTagTax => _capabilities.contains(taxCapability);

  /// True, wenn der Server je Umsatz das Ende einer Garantie speichert.
  bool get canSetWarranty => _capabilities.contains(warrantyCapability);

  /// True, wenn der Server das Vermögen über die letzten Monate meldet.
  bool get canShowNetWorthHistory => _capabilities.contains(netWorthCapability);

  /// Vermögen an Monatsenden und heute, das Älteste zuerst; leer, wenn unbekannt.
  Future<List<({DateTime day, int cents})>> loadNetWorthHistory() async {
    try {
      final response = await _read(_apiClient.netWorthHistory);
      final raw = response['history'];
      return [
        if (raw is List)
          for (final entry in raw.whereType<Map>())
            if (entry['cents'] is int &&
                DateTime.tryParse('${entry['date']}') != null)
              (
                day: DateTime.parse('${entry['date']}'),
                cents: entry['cents'] as int,
              ),
      ];
    } catch (error) {
      await _describeFailure(error);
      return const [];
    }
  }

  /// True, wenn der Server die Steuerübersicht und Garantien zeigt.
  bool get canShowPapers => _capabilities.contains(papersCapability);

  /// Buchungen für die Steuererklärung vorschlagen und gesammelt übernehmen.
  bool get canSuggestTax =>
      _capabilities.contains(taxSuggestionsCapability) && !isReadOnly;

  /// Käufe mit PayPal „Später bezahlen“ und ihre Raten.
  bool get canShowPaypalCredit =>
      _capabilities.contains(paypalCreditCapability) && !isReadOnly;

  /// Zwölf Monate vorausschauen, mit „Was wäre, wenn“.
  bool get canShowOutlook =>
      _capabilities.contains(outlookCapability) && !isReadOnly;

  /// Kredite, Dispo, Karten und PayPal-Raten gemeinsam planen.
  bool get canPlanDebts =>
      _capabilities.contains(debtPlanCapability) && !isReadOnly;

  /// Wünsche aufschreiben und nach der Bedenkzeit entscheiden.
  bool get canShowWishes =>
      _capabilities.contains(wishesCapability) && !isReadOnly;

  /// Je Budget wählen, ob nach jedem Kauf eine Mitteilung kommt.
  bool get canSetBudgetBrake =>
      _capabilities.contains(budgetBrakeCapability) &&
      canEditBudgets &&
      !isReadOnly;

  /// Kassenbon nach Artikeln aufteilen.
  bool get canSplitReceipt =>
      _capabilities.contains(receiptItemsCapability) && !isReadOnly;

  /// Geschätzte Steuer auf Fonds, die die Bank im Januar einzieht.
  bool get canShowVorab =>
      _capabilities.contains(vorabCapability) && !isReadOnly;

  /// Freistellungsaufträge ansehen und pflegen.
  bool get canShowExemption =>
      _capabilities.contains(exemptionCapability) && !isReadOnly;

  /// Was eingetroffen ist, seit dieses Gerät es zuletzt als gelesen markiert hat; null, wenn
  /// nichts kam oder der Server älter ist.
  ServerNews? get news => _news;

  /// Markiert die Neuigkeiten auf dem Server als gelesen und blendet sie hier aus.
  Future<void> markNewsRead() async {
    _news = null;
    _notifyIfMounted();
    try {
      await _apiClient.markNewsSeen();
    } catch (error) {
      // Sie erscheinen beim nächsten Laden einfach wieder.
      await _describeFailure(error);
    }
  }

  /// Steuerübersicht und Garantien. Entweder die Daten oder die Meldung ist gesetzt.
  Future<({PapersOverview? data, String? error})> loadPapers({
    int? year,
  }) async {
    try {
      final response = await _read(() => _apiClient.papers(year: year));
      return (data: PapersOverview.fromJson(response), error: null);
    } catch (error) {
      return (data: null, error: await _describeFailure(error));
    }
  }

  /// True, wenn der Server Umsätze auflistet, die noch eine Kategorie brauchen.
  bool get canTriage => _capabilities.contains(triageCapability);

  /// True, wenn der Server Budgets aus früheren Ausgaben vorschlägt.
  bool get canSuggestBudgets => _capabilities.contains(suggestCapability);

  /// Umsätze ohne echte Kategorie zum Stand des letzten Ladens.
  int get triageTotal => _triageTotal;

  /// Spending that sits in no real category, in cents.
  int get triageExpenseCents => _triageExpenseCents;

  /// Die nächsten zu sortierenden Umsätze. Entweder die Liste oder die Meldung ist gesetzt.
  Future<({List<ServerTransaction> items, int total, String? error})>
  loadTriage() async {
    try {
      final response = await _read(_apiClient.triage);
      _applyTriage(response);
      _notifyIfMounted();
      return (
        items: ServerTransaction.listFrom(response),
        total: _triageTotal,
        error: null,
      );
    } catch (error) {
      return (
        items: const <ServerTransaction>[],
        total: _triageTotal,
        error: await _describeFailure(error),
      );
    }
  }

  void _applyTriage(Map<String, dynamic> response) {
    final total = response['total'];
    final spent = response['expense_cents'];
    _triageTotal = total is int ? total : 0;
    _triageExpenseCents = spent is int ? spent : 0;
  }

  /// Aus den letzten vollen Monaten vorgeschlagene Budgets.
  Future<({List<BudgetSuggestion> items, int months, String? error})>
  loadBudgetSuggestions() async {
    try {
      final response = await _read(_apiClient.budgetSuggestions);
      final months = response['months'];
      return (
        items: BudgetSuggestion.listFrom(response),
        months: months is int ? months : 0,
        error: null,
      );
    } catch (error) {
      return (
        items: const <BudgetSuggestion>[],
        months: 0,
        error: await _describeFailure(error),
      );
    }
  }

  /// True, wenn der Server den Abruf bei den Banken meldet und startet.
  bool get canSyncBanks => _capabilities.contains(syncCapability);

  /// Zustand des Bankabrufs zum Stand des letzten Ladens; null bei älteren Servern.
  ServerSyncStatus? get syncStatus => _syncStatus;

  /// True, solange ein aus dieser App gestarteter Abruf läuft.
  bool get bankSyncRunning => _bankSyncRunning;

  DateTime get now => _clock();

  /// Ob sich Werte von Geldanlagen und Krediten auf diesem Handy eintragen lassen.
  bool get canEditAccountValues =>
      _capabilities.contains(accountValueCapability) && !isReadOnly;

  /// Trägt den heutigen Wert einer Geldanlage oder die Restschuld eines Kredits ein.
  /// Null, wenn es geklappt hat, sonst die anzuzeigende Meldung.
  Future<String?> setAccountValue(int accountId, int cents) => _write(
    () => _apiClient.setAccountValue(accountId, cents),
    capability: accountValueCapability,
  );

  /// Ob sich eine ablaufende Bank-Einwilligung von diesem Handy aus verlängern lässt.
  bool get canRenewBanks =>
      _capabilities.contains(bankRenewCapability) && !isReadOnly;

  /// Fragt den Server nach der Seite der Bank, die eine Einwilligung verlängert.
  Future<({String? url, String? error})> startBankRenewal(int id) async {
    try {
      final data = await _apiClient.startBankRenewal(id);
      final url = data['url'];
      if (url is String && url.startsWith('https://')) {
        return (url: url, error: null);
      }
      return (url: null, error: 'Der Server hat keinen Link geliefert.');
    } catch (error) {
      return (url: null, error: await _describeFailure(error));
    }
  }

  /// Übergibt die Adresse aus dem Browser an den Server. Null, wenn die Einwilligung
  /// verlängert ist, sonst die anzuzeigende Meldung.
  Future<String?> completeBankRenewal(String address) => _write(
    () => _apiClient.completeBankRenewal(address),
    capability: bankRenewCapability,
  );

  /// Ruft bei den Banken ab und lädt danach alles neu. Gibt den anzuzeigenden
  /// Satz zurück: was eingetroffen ist oder warum nichts passiert ist.
  Future<String> startBankSync() async {
    if (_bankSyncRunning) return 'Der Abruf läuft schon.';
    return _followBankSync(
      () => _apiClient.startSync(interactive: canAnswerBanks),
    );
  }

  /// Ob dieses Handy beantworten kann, was eine Bank während eines Abrufs fragt.
  bool get canAnswerBanks =>
      _capabilities.contains(syncTanCapability) && !isReadOnly;

  /// Was eine Bank gerade fragt; null, sobald es von hier beantwortet wurde.
  BankQuestion? get bankQuestion {
    final question = canAnswerBanks ? _syncStatus?.question : null;
    return question?.qid == _answeredQid ? null : question;
  }

  /// Beantwortet die Rückfrage der Bank oder gibt den Abruf mit [cancel] auf. Null,
  /// wenn der Server es angenommen hat, sonst die anzuzeigende Meldung.
  Future<String?> answerBankQuestion(
    String qid, {
    String? value,
    bool cancel = false,
  }) async {
    try {
      final answered = await _apiClient.answerSync(
        qid,
        value: value,
        cancel: cancel,
      );
      _answeredQid = qid;
      _syncStatus = ServerSyncStatus.fromJson(answered);
      _notifyIfMounted();
    } catch (error) {
      return _describeFailure(error);
    }
    // Nach einem Neustart der App beobachtet noch niemand den Abruf.
    if (!_bankSyncRunning) {
      unawaited(_followBankSync(() => _read(_apiClient.syncStatus)));
    }
    return null;
  }

  Future<String> _followBankSync(
    Future<Map<String, dynamic>> Function() first,
  ) async {
    _bankSyncRunning = true;
    _notifyIfMounted();
    try {
      var state = ServerSyncStatus.fromJson(await first());
      // Bis zu zwei Minuten; eine Bank, die länger braucht, wird auf dem Server fertig.
      // Eine Rückfrage der Bank bleibt fünf Minuten offen, also länger warten.
      var rounds = 40;
      for (var round = 0; state.running && round < rounds; round += 1) {
        if (state.question != null) rounds = 140;
        _syncStatus = state;
        _notifyIfMounted();
        await Future<void>.delayed(_syncPollInterval);
        if (_disposed) return '';
        state = ServerSyncStatus.fromJson(await _read(_apiClient.syncStatus));
      }
      _syncStatus = state;
      await _synchronize();
      if (state.running) {
        return 'Der Abruf läuft noch. Zieh die Seite gleich noch einmal '
            'herunter.';
      }
      if (state.errors.isNotEmpty) return state.errors.join('\n');
      return switch (state.added) {
        0 => 'Abgerufen. Es gibt keine neuen Buchungen.',
        1 => 'Abgerufen: eine neue Buchung.',
        _ => 'Abgerufen: ${state.added} neue Buchungen.',
      };
    } catch (error) {
      return _describeFailure(error);
    } finally {
      _bankSyncRunning = false;
      _notifyIfMounted();
    }
  }

  /// True, wenn die App ein Bargeldkonto auf dem Server anlegen darf.
  bool get canCreateAccounts => _capabilities.contains(accountsCapability);

  /// True, wenn der Server Belege zu Umsätzen aufbewahrt.
  bool get canUseReceipts => _capabilities.contains(receiptsCapability);

  /// True, wenn sich Ausgaben mit dem Haushalt teilen lassen.
  bool get canShareExpenses => _capabilities.contains(sharingCapability);

  /// Ob der Server diesem Handy das Änderungsprotokoll zeigt.
  bool get canShowChanges =>
      _capabilities.contains(changesCapability) && !isReadOnly;

  /// Ob dieses Handy Projekte, Sparziele und Kategorien pflegen darf.
  bool get canManage => _capabilities.contains(manageCapability) && !isReadOnly;

  /// Ob sich eigene Kategorien verschieben und löschen lassen (Kassensturz 0.3.180).
  bool get canMoveCategories =>
      canManage && _capabilities.contains(categoriesManageCapability);

  /// Medaillen, Abzeichen und Wochen-Challenge (Kassensturz 0.3.181).
  bool get canShowRewards =>
      _capabilities.contains(rewardsCapability) && !isReadOnly;

  /// Mitteilungen zeigt das Handy selbst (Kassensturz 0.3.182).
  bool get canUseNotices =>
      _capabilities.contains(noticesCapability) && !isReadOnly;

  ServerRewards? _rewards;
  ServerRewards? get rewards => _rewards;

  /// Merkt sich auf dem Server, was schon gefeiert wurde. Geht das schief, kommt
  /// der Glückwunsch beim nächsten Laden noch einmal.
  Future<void> celebrated(List<Reward> shown) async {
    _rewards = _rewards?.celebrated();
    _notifyIfMounted();
    await request(
      'POST',
      '/api/v1/rewards/seen',
      body: {
        'keys': [for (final reward in shown) reward.key],
      },
    );
  }

  /// Ob dieses Handy Konten anlegen, umbenennen und ausblenden darf.
  bool get canManageAccounts =>
      _capabilities.contains(accountsManageCapability) && !isReadOnly;

  bool get canCustomizeAccounts =>
      canManageAccounts && _capabilities.contains('accounts.presentation');

  /// Ob dieses Handy Kontoauszüge an den Server schicken darf.
  bool get canImportStatements =>
      _capabilities.contains(importCapability) && !isReadOnly;

  /// Ob der Server diesem Handy Projekte zeigt.
  bool get canShowProjects => _capabilities.contains(projectsCapability);

  /// Ob der Server den Monatsbericht und das Jahr als PDF schreibt.
  bool get canShowReport => _capabilities.contains(reportCapability);

  /// Ob der Server den Jahresrückblick anbietet.
  bool get canShowYear => _capabilities.contains(yearCapability);

  /// Ob der Server alle Buchungen bei einem Empfänger zusammenfasst.
  bool get canShowPayee => _capabilities.contains(payeeCapability);

  /// Ob der Server ähnliche Empfänger zusammenfasst und dieses Handy sie
  /// trennen und wieder zusammenfassen kann.
  bool get canGroupPayees =>
      _capabilities.contains(payeeGroupCapability) && !isReadOnly;

  /// Ob der Server Kassenbons lesen kann (Betrag, Datum, Geschäft).
  bool get canScanReceipts =>
      _capabilities.contains(scanCapability) &&
      _capabilities.contains(receiptsCapability);

  /// Ob dieses Handy die eigenen Regeln ansehen und ändern kann.
  bool get canManageRules =>
      _capabilities.contains(rulesCapability) && !isReadOnly;

  /// Ob dieses Handy eine Buchung auf mehrere Kategorien aufteilen kann.
  bool get canSplit => _capabilities.contains(splitCapability) && !isReadOnly;

  /// Ob dieses Handy mehrere Buchungen auf einmal zuordnen kann.
  bool get canBulkEdit => _capabilities.contains(bulkCapability) && !isReadOnly;

  /// Ob der Server alle Vorschläge in „Zuordnen“ auf einmal übernehmen kann.
  bool get canAcceptSuggestions =>
      _capabilities.contains(triageAcceptCapability) && !isReadOnly;

  /// Ob der Server Ladungen aus Ladecockpit kennt.
  bool get canShowCharging => _capabilities.contains(chargingCapability);

  /// Ob der Server für dieses Handy Tilgungspläne von Krediten berechnet.
  bool get canShowLoans => _capabilities.contains(loansCapability);

  /// Ob der Server alle Kredite auf einer Seite zusammenfasst (Kassensturz 0.3.117).
  bool get canListLoans => _capabilities.contains(loansListCapability);

  /// Ob dieses Handy regelmäßige Umbuchungen pflegen darf (Kassensturz 0.3.141).
  bool get canManageTransfers =>
      _capabilities.contains(transfersCapability) && !isReadOnly;

  /// Legt eine Umbuchung an, bestätigt eine erkannte, schließt eine aus oder
  /// entfernt eine Regel. Null, wenn es geklappt hat.
  Future<String?> changeTransfer(
    Future<Map<String, dynamic>> Function(MobileApiClient api) call,
  ) => _write(() => call(_apiClient), capability: transfersCapability);

  /// Ob der Server die Prognose eines Girokontos aufschlüsselt (Kassensturz 0.3.139).
  bool get canShowAccountForecast =>
      _capabilities.contains(accountForecastCapability);

  /// Ob der Server den Dispo eines Girokontos kennt (Kassensturz 0.3.132).
  bool get canEditOverdraft =>
      canManageAccounts && _capabilities.contains(overdraftCapability);

  /// Ob der Server den Wert einer Immobilie in Landeswährung zeigt (Kassensturz 0.3.204).
  bool get canSetLocalCurrency =>
      canManageAccounts && _capabilities.contains(localCurrencyCapability);

  /// Ob der Server den Dispozins einer Bank im Netz suchen kann.
  bool get canSearchOverdraftRate =>
      canEditOverdraft && _capabilities.contains(overdraftSearchCapability);

  /// Ob sich ein Kredit mit dem Empfänger seiner Rate verknüpfen lässt (Kassensturz 0.3.118).
  bool get canLinkLoans =>
      _capabilities.contains(loansLinkCapability) && !isReadOnly;

  /// Jede Abbuchung an den Empfänger von [transactionId] zählt als Rate des Kredits
  /// [accountId]; null löst die Verknüpfung. Null, wenn es geklappt hat.
  Future<String?> linkLoanPayee(int accountId, int? transactionId) => _write(
    () => _apiClient.linkLoanPayee(accountId, transactionId),
    capability: loansLinkCapability,
  );

  /// Ob sich auf diesem Handy ein Kredit samt Restschuld, Zins und Rate anlegen lässt.
  bool get canCreateLoans => canManageAccounts && canEditAccountValues;

  /// Legt einen Kredit an und trägt Restschuld, Sollzins und Monatsrate ein.
  /// Null, wenn es geklappt hat, sonst die anzuzeigende Meldung.
  Future<String?> createLoan({
    required String name,
    int? restCents,
    int? rateMilli,
    int? paymentCents,
    int? balloonCents,
    String? maturesOn,
    int? amountCents,
    String? startOn,
    int? downCents,
  }) => _write(() async {
    final created = await _apiClient.createAccount(name, 'kredit');
    final account = created['account'];
    final id = account is Map ? account['id'] : null;
    if (id is! int) {
      throw const FormatException('Der Server hat kein Konto zurückgegeben.');
    }
    if (restCents != null) await _apiClient.setAccountValue(id, restCents);
    final terms = <String, dynamic>{
      'loan_rate_milli': ?rateMilli,
      'loan_payment_cents': ?paymentCents,
      'loan_balloon_cents': ?balloonCents,
      'matures_on': ?maturesOn,
      'loan_amount_cents': ?amountCents,
      'loan_start': ?startOn,
      'loan_down_cents': ?downCents,
    };
    if (terms.isNotEmpty) await _apiClient.updateAccount(id, terms);
    return created;
  }, capability: accountsManageCapability);

  /// Legt ein Konto an und trägt gleich den heutigen Wert und beim Fahrzeug den
  /// Wertverlust ein. Null, wenn es geklappt hat, sonst die anzuzeigende Meldung.
  Future<String?> createAccountWithValue(
    String name,
    String kind, {
    int? valueCents,
    int? depreciationMilli,
    String? assetDetails,
    String? localCurrency,
    Map<String, dynamic> presentation = const {},
  }) => _write(() async {
    final created = await _apiClient.createAccount(
      name,
      kind,
      presentation: presentation,
    );
    final account = created['account'];
    final id = account is Map ? account['id'] : null;
    if (id is! int) {
      throw const FormatException('Der Server hat kein Konto zurückgegeben.');
    }
    if (valueCents != null) await _apiClient.setAccountValue(id, valueCents);
    final extra = <String, dynamic>{
      if (depreciationMilli != null && depreciationMilli != 0)
        'depreciation_milli': depreciationMilli,
      'asset_details': ?assetDetails,
      'local_currency': ?localCurrency,
    };
    if (extra.isNotEmpty) await _apiClient.updateAccount(id, extra);
    return created;
  }, capability: accountsManageCapability);

  /// Ob dieses Handy Hinweise abhaken und Ausgaben und Einnahmen planen kann.
  bool get canManagePlans =>
      _capabilities.contains(plansCapability) && !isReadOnly;

  /// True, sobald der Server angekündigt hat, dass er manuelle Umsätze annimmt.
  bool get canWriteTransactions => _capabilities.contains(writeCapability);

  /// True, wenn dieses Handy einem Kind des Haushalts gehört: Es zeigt
  /// das eigene Geld dieser Person und kann nichts ändern.
  bool get isReadOnly => _readOnly;

  /// True, wenn der Server geantwortet hat, aber älter ist, als diese App erwartet. Einem
  /// Handy nur zum Lesen fehlen dieselben Fähigkeiten absichtlich.
  bool get serverNeedsUpdate =>
      _session != null &&
      _serverVersion != null &&
      !canWriteTransactions &&
      !_readOnly;

  List<ServerAccount> get accounts => _accounts;
  List<ServerAccount> get manualAccounts =>
      _accounts.where((account) => account.manualEntries).toList();
  List<ServerCategory> get categories => _categories;
  List<ServerContract> get contracts => _contracts;
  bool get contractsLoading => _contractsLoading;
  String? get contractsError => _contractsError;

  /// True, sobald der Server „Kann ich mir das leisten?“ beantwortet.
  bool get canAfford => _capabilities.contains(affordCapability);

  /// Fragt den Server, was ein Kauf bedeuten würde. Entweder die Antwort oder die
  /// anzuzeigende Meldung ist gesetzt. Nichts wird gespeichert.
  Future<({Map<String, dynamic>? answer, String? error})> afford(
    int amountCents,
  ) async {
    if (_session == null) {
      return (
        answer: null,
        error: describeMobileError(const MobileSessionExpiredException()),
      );
    }
    try {
      return (answer: await _apiClient.afford(amountCents), error: null);
    } catch (error) {
      _unreachable = isConnectivityFailure(error);
      await _clearLocalSessionIfExpired(error);
      _notifyIfMounted();
      return (answer: null, error: describeMobileError(error));
    }
  }

  /// True, wenn diese Person Budgets führen kann, die nur eigene Konten zählen.
  bool get canEditOwnBudgets => _capabilities.contains(ownBudgetCapability);

  /// True, sobald der Server Vertragsänderungen annimmt und Schreiben erstellt.
  bool get canEditContracts => _capabilities.contains(contractCapability);

  /// Der Server kennt mehrere Einkommen mit Hauptgehalt und nimmt welche von Hand an.
  bool get canEditIncomes => _capabilities.contains(incomeCapability);

  /// Ob der Server das Einkommen der letzten zwölf Monate liefert.
  bool get canShowIncomeHistory =>
      _capabilities.contains(incomeHistoryCapability);

  /// Ob der Server Verträge und Budgets der letzten zwölf Monate liefert.
  bool get canShowPlanningHistory =>
      _capabilities.contains(planningHistoryCapability);

  /// True, sobald der Server Budgetänderungen aus der App annimmt.
  bool get canEditBudgets => _capabilities.contains(budgetCapability);

  /// True, wenn der Server Budgets nach einer Strategie wie 50/30/20 aufteilt.
  bool get canUseBudgetStrategy =>
      _capabilities.contains(strategyCapability) &&
      _capabilities.contains(budgetCapability);

  /// True, sobald der Server die Zahlen für die Auswertungsseite anbietet.
  bool get canShowStats => _capabilities.contains(statsCapability);

  /// Die zuletzt mit [loadStats] geladene Auswertung, wie der Server sie geschickt hat.
  Map<String, dynamic>? get stats => _stats;
  bool get statsLoading => _statsLoading;
  String? get statsError => _statsError;

  /// True, sobald der Server Umsätze durchsuchen und nach Art trennen kann.
  bool get canSearchTransactions => _capabilities.contains(searchCapability);

  int? get filterAccountId => _filterAccountId;
  int? get filterCategoryId => _filterCategoryId;
  String get filterSearch => _filterSearch;

  /// 'in' für Einnahmen, 'out' für Ausgaben, null für beides.
  String? get filterKind => _filterKind;

  /// Der Monat der Auswertung als 'YYYY-MM', null für alle Monate.
  String? get filterMonth => _filterMonth;

  /// 'own' zeigt nur die Konten dieser Person, 'shared' nur die gemeinsamen,
  /// null beides. Gilt für die Umsätze und die Auswertung.
  String? get viewPart => _viewPart;

  /// Ob sich Umsätze und Auswertung in das trennen lassen, was dieser Person
  /// gehört, und das, was der Haushalt teilt.
  bool get canFilterParts {
    if (!_capabilities.contains(partsCapability) || isReadOnly) return false;
    final household = _overview?['household'];
    return household is Map &&
        household['private_accounts'] == true &&
        household['person'] is Map;
  }

  Future<void> setViewPart(String? part) async {
    if (part == _viewPart) return;
    _viewPart = part;
    final stats = _stats != null;
    await refreshTransactions();
    if (stats) await loadStats(month: _statsMonth);
  }

  bool get hasTransactionFilter =>
      _filterAccountId != null ||
      _filterCategoryId != null ||
      _filterSearch.isNotEmpty ||
      _filterKind != null ||
      _filterMonth != null;

  Future<void> restore() async {
    _isLoading = true;
    _errorMessage = null;
    _notifyIfMounted();
    try {
      _session = await _apiClient.loadSession();
    } catch (_) {
      // Eine gespeicherte Sitzung, die sich nicht lesen lässt (zum Beispiel nach dem
      // Wiederherstellen einer Gerätesicherung ohne ihren Schlüssel), kann nie wieder
      // funktionieren. Sie entfernen, damit die App nicht bei jedem Start scheitert.
      _session = null;
      try {
        await _apiClient.discardSession();
      } catch (_) {
        // Mehr lässt sich nicht tun; eine neue Kopplung überschreibt den Eintrag.
      }
      _errorMessage =
          'Die gespeicherte Sitzung konnte nicht gelesen werden. '
          'Bitte richte die Verbindung erneut ein.';
    }
    if (_session != null) await _synchronize();
    _isLoading = false;
    _notifyIfMounted();
  }

  Future<bool> pair({
    required String serverUrl,
    required String pairingSecret,
    required String deviceName,
    String? internalUrl,
  }) async {
    _isBusy = true;
    _errorMessage = null;
    _statusMessage = null;
    _notifyIfMounted();
    try {
      _session = await _apiClient.pair(
        serverUrl: serverUrl,
        pairingSecret: pairingSecret,
        deviceName: deviceName,
        internalUrl: internalUrl,
      );
      _unreachable = false;
      _statusMessage = 'Gerät wurde sicher mit Kassensturz gekoppelt.';
      await _synchronize();
      return true;
    } catch (error) {
      _errorMessage = describeMobileError(error);
      await _clearLocalSessionIfExpired(error);
      return false;
    } finally {
      _isBusy = false;
      _notifyIfMounted();
    }
  }

  Future<bool> checkServer(String serverUrl) async {
    _isBusy = true;
    _errorMessage = null;
    _statusMessage = null;
    _notifyIfMounted();
    try {
      final result = await _apiClient.health(serverUrl: serverUrl);
      final server = result['server'];
      final serverName = server is Map ? server['name'] : null;
      _statusMessage = serverName is String
          ? 'Server gefunden: $serverName.'
          : 'Kassensturz-Server erfolgreich geprüft.';
      return true;
    } catch (error) {
      _errorMessage = describeMobileError(error);
      return false;
    } finally {
      _isBusy = false;
      _notifyIfMounted();
    }
  }

  /// Prüft die gespeicherte Verbindung und lädt alle Daten neu, wenn sie funktioniert.
  Future<bool> checkConnection() async {
    _isBusy = true;
    _errorMessage = null;
    _statusMessage = null;
    _notifyIfMounted();
    try {
      final reachable = await _synchronize();
      if (reachable) {
        _statusMessage = _serverVersion == null
            ? 'Verbindung erfolgreich geprüft.'
            : 'Verbunden mit Kassensturz $_serverVersion.';
      } else {
        _errorMessage = _financeError;
      }
      return reachable;
    } finally {
      _isBusy = false;
      _notifyIfMounted();
    }
  }

  /// Meldet dieses Gerät auf dem Server ab und entfernt die lokale Sitzung.
  Future<void> logout() async {
    _isBusy = true;
    _errorMessage = null;
    _statusMessage = null;
    _notifyIfMounted();
    try {
      await _apiClient.logout();
      _statusMessage = 'Dieses Gerät wurde abgemeldet.';
    } catch (error) {
      _errorMessage =
          '${describeMobileError(error)} '
          'Die lokale Sitzung wurde trotzdem entfernt.';
    } finally {
      _session = await _apiClient.loadSession();
      if (_session == null) _forgetServerData();
      _isBusy = false;
      _notifyIfMounted();
    }
  }

  Future<void> loadFinancialData() async {
    await _synchronize();
  }

  /// Lädt neu, wenn die App in den Vordergrund zurückkehrt und die Daten älter
  /// als [maxAge] sind. Auch der Moment, eine verlorene Verbindung neu zu versuchen.
  Future<void> refreshIfStale({
    Duration maxAge = const Duration(minutes: 1),
  }) async {
    if (_session == null || _financeLoading || _isBusy) return;
    final last = _lastSyncAt;
    if (last != null && _clock().difference(last) < maxAge) return;
    await _synchronize();
  }

  /// Lädt Identität, Übersicht, Umsätze und Referenzlisten. Gibt false zurück,
  /// wenn der Server nicht erreichbar war oder die Sitzung endete.
  Future<bool> _synchronize() async {
    if (_session == null) return false;
    _financeLoading = true;
    _financeError = null;
    _notifyIfMounted();
    Object? failure;
    try {
      final identity = await _read(_apiClient.me);
      _applyIdentity(identity);
    } catch (error) {
      failure = error;
    }
    if (failure == null) {
      try {
        _overview = await _read(_apiClient.overview);
      } catch (error) {
        failure = error;
      }
      try {
        _transactionPage = await _read(_loadTransactionPage);
      } catch (error) {
        failure ??= error;
      }
      if (canSyncBanks) {
        try {
          _syncStatus = ServerSyncStatus.fromJson(
            await _read(_apiClient.syncStatus),
          );
        } catch (_) {
          // Die Zahlen sind ohne das vollständig; die Zeile bleibt einfach, wie sie ist.
        }
      } else {
        _syncStatus = null;
      }
      if (_capabilities.contains(newsCapability)) {
        try {
          final found = ServerNews.fromJson(await _read(_apiClient.news));
          _news = found.count > 0 ? found : null;
        } catch (_) {
          // Eine Zugabe; die Zahlen hängen nicht davon ab.
        }
      } else {
        _news = null;
      }
      if (canTriage) {
        try {
          _applyTriage(await _read(() => _apiClient.triage(limit: 1)));
        } catch (_) {
          // Nur der Hinweis auf der Budgetseite hängt davon ab.
        }
      } else {
        _triageTotal = 0;
        _triageExpenseCents = 0;
      }
      if (canShowRewards) {
        try {
          _rewards = ServerRewards.fromJson(
            await _read(() => _apiClient.call('GET', '/api/v1/rewards')),
          );
        } catch (_) {
          // Eine Zugabe; die Zahlen hängen nicht davon ab.
        }
      } else {
        _rewards = null;
      }
      if (canWriteTransactions) {
        try {
          final results = await Future.wait([
            _read(_apiClient.accounts),
            _read(_apiClient.categories),
          ]);
          _accounts = ServerAccount.listFrom(results[0]);
          _categories = ServerCategory.listFrom(results[1]);
        } catch (error) {
          failure ??= error;
        }
      }
    }
    if (failure == null) {
      _unreachable = false;
      _lastSyncAt = _clock();
    } else {
      _unreachable = isConnectivityFailure(failure);
      _financeError = describeMobileError(failure);
      await _clearLocalSessionIfExpired(failure);
    }
    _financeLoading = false;
    _notifyIfMounted();
    return failure == null;
  }

  void _applyIdentity(Map<String, dynamic> identity) {
    final server = identity['server'];
    final version = server is Map ? server['version'] : null;
    _serverVersion = version is String ? version : null;
    final capabilities = identity['capabilities'];
    _capabilities = capabilities is List
        ? capabilities.whereType<String>().toSet()
        : const {};
    final household = identity['household'];
    _readOnly = household is Map && household['read_only'] == true;
  }

  /// Ein älterer Server ignoriert unbekannte Parameter und würde mit der ungefilterten
  /// Liste antworten, deshalb werden Suche und Art nur gesendet, wenn er sie kennt.
  Future<Map<String, dynamic>> _loadTransactionPage({int offset = 0}) {
    return _apiClient.transactions(
      offset: offset,
      month: _filterMonth,
      accountId: _filterAccountId,
      categoryId: _filterCategoryId,
      search: canSearchTransactions ? _filterSearch : null,
      kind: canSearchTransactions ? _filterKind : null,
      part: canFilterParts ? _viewPart : null,
    );
  }

  /// Lesende Aufrufe ändern nichts auf dem Server, eine automatische Wiederholung
  /// nach einem Transportfehler ist also sicher.
  Future<Map<String, dynamic>> _read(
    Future<Map<String, dynamic>> Function() call,
  ) async {
    try {
      return await call();
    } on MobileNetworkException {
      await Future<void>.delayed(_readRetryDelay);
      return call();
    }
  }

  Future<void> loadMoreTransactions() async {
    if (_session == null || _financeLoading) return;
    final current = _transactionPage;
    if (current == null) {
      await loadFinancialData();
      return;
    }
    final offset =
        (current['offset'] as int? ?? 0) + (current['limit'] as int? ?? 50);
    if (offset >= transactionTotal) return;
    _financeLoading = true;
    _financeError = null;
    _notifyIfMounted();
    try {
      final next = await _read(() => _loadTransactionPage(offset: offset));
      final combined = <Map<String, dynamic>>[
        ...transactionItems,
        if (next['items'] is List)
          ...List<Map<String, dynamic>>.from(
            (next['items'] as List).whereType<Map>().map(
              Map<String, dynamic>.from,
            ),
          ),
      ];
      _transactionPage = {
        ...next,
        'items': combined,
        'offset': 0,
        'limit': combined.length,
      };
      _unreachable = false;
    } catch (error) {
      await _recordReadFailure(error);
    } finally {
      _financeLoading = false;
      _notifyIfMounted();
    }
  }

  Future<void> refreshTransactions() async {
    if (_session == null) return;
    _financeLoading = true;
    _financeError = null;
    _notifyIfMounted();
    try {
      _transactionPage = await _read(_loadTransactionPage);
      _unreachable = false;
      _lastSyncAt = _clock();
    } catch (error) {
      await _recordReadFailure(error);
    } finally {
      _financeLoading = false;
      _notifyIfMounted();
    }
  }

  /// Beschränkt die Umsatzliste auf ein Konto und/oder eine Kategorie.
  Future<void> setTransactionFilter({int? accountId, int? categoryId}) async {
    if (accountId == _filterAccountId && categoryId == _filterCategoryId) {
      return;
    }
    _filterAccountId = accountId;
    _filterCategoryId = categoryId;
    await refreshTransactions();
  }

  /// Durchsucht Gegenpartei, Verwendungszweck und Notiz. Leerer Text beendet die Suche.
  Future<void> setTransactionSearch(String text) async {
    final search = text.trim();
    if (search == _filterSearch) return;
    _filterSearch = search;
    await refreshTransactions();
  }

  /// Zeigt nur einen Monat ('YYYY-MM'), im Gehaltsmonat von Gehalt zu Gehalt;
  /// null zeigt alle.
  Future<void> setTransactionMonth(String? month) async {
    if (month == _filterMonth) return;
    _filterMonth = month;
    await refreshTransactions();
  }

  /// 'in' zeigt nur Einnahmen, 'out' nur Ausgaben, null beides.
  Future<void> setTransactionKind(String? kind) async {
    if (kind == _filterKind) return;
    _filterKind = kind;
    await refreshTransactions();
  }

  /// Lädt die Auswertung für [month] ('YYYY-MM'); null ist der laufende Monat.
  /// Die vorige Auswertung bleibt sichtbar, bis die neue da ist.
  Future<void> loadStats({String? month}) async {
    if (_session == null || _statsLoading || !canShowStats) return;
    _statsMonth = month;
    _statsLoading = true;
    _statsError = null;
    _notifyIfMounted();
    try {
      final part = canFilterParts ? _viewPart : null;
      _stats = await _read(() => _apiClient.stats(month: month, part: part));
      _unreachable = false;
    } catch (error) {
      _unreachable = isConnectivityFailure(error);
      _statsError = describeMobileError(error);
      await _clearLocalSessionIfExpired(error);
    } finally {
      _statsLoading = false;
      _notifyIfMounted();
    }
  }

  Future<void> loadContracts() async {
    if (_session == null || _contractsLoading) return;
    _contractsLoading = true;
    _contractsError = null;
    _notifyIfMounted();
    try {
      _contracts = ServerContract.listFrom(await _read(_apiClient.contracts));
      _unreachable = false;
    } catch (error) {
      _unreachable = isConnectivityFailure(error);
      _contractsError = describeMobileError(error);
      await _clearLocalSessionIfExpired(error);
    } finally {
      _contractsLoading = false;
      _notifyIfMounted();
    }
  }

  /// Legt einen manuellen Umsatz an. Gibt bei Erfolg null zurück, sonst die
  /// anzuzeigende Meldung. Der Aufrufer behält [fields] für einen neuen Versuch unverändert,
  /// damit der Server die Wiederholung an ihrer `client_request_id` erkennt.
  /// Fügt ein Konto für von Hand erfasste Einträge hinzu. Gibt bei Erfolg null zurück,
  /// sonst die anzuzeigende Meldung.
  Future<String?> createCashAccount(String name, {int? balanceCents}) => _write(
    () => _apiClient.createCashAccount(name, balanceCents: balanceCents),
    capability: accountsCapability,
  );

  Future<String?> createProject(String name, {int? budgetCents}) => _write(
    () => _apiClient.createProject(name, budgetCents: budgetCents),
    capability: manageCapability,
  );

  Future<String?> saveGoal(int? id, Map<String, dynamic> fields) => _write(
    () => _apiClient.saveGoal(id, fields),
    capability: manageCapability,
  );

  Future<String?> deleteGoal(int id) =>
      _write(() => _apiClient.deleteGoal(id), capability: manageCapability);

  Future<String?> saveCategory(int? id, String name, {int? parentId}) => _write(
    () => _apiClient.saveCategory(id, name, parentId: parentId),
    capability: manageCapability,
  );

  Future<String?> forgetLearned(int id) =>
      _write(() => _apiClient.forgetLearned(id), capability: manageCapability);

  /// Legt ein Konto ohne Bankabruf an. Null bei Erfolg, sonst die Meldung.
  Future<String?> createAccount(
    String name,
    String kind, {
    Map<String, dynamic> presentation = const {},
  }) => _write(
    () => _apiClient.createAccount(name, kind, presentation: presentation),
    capability: accountsManageCapability,
  );

  /// Ändert Name, Zins oder Rate eines Kontos oder blendet es aus.
  Future<String?> updateAccount(int id, Map<String, dynamic> changes) => _write(
    () => _apiClient.updateAccount(id, changes),
    capability: accountsManageCapability,
  );

  Future<({List<Map<String, dynamic>> items, String? error})>
  loadAccountCategories() async {
    try {
      final response = await _apiClient.accountCategories();
      final items = response['items'] as List? ?? const [];
      return (
        items: items.whereType<Map<String, dynamic>>().toList(),
        error: null,
      );
    } on Object catch (error) {
      return (
        items: const <Map<String, dynamic>>[],
        error: await _describeFailure(error),
      );
    }
  }

  Future<({int? id, String? error})> createAccountCategory(String name) async {
    try {
      final category = await _apiClient.createAccountCategory(name);
      return (id: category['id'] as int, error: null);
    } on Object catch (error) {
      return (id: null, error: await _describeFailure(error));
    }
  }

  Future<Uint8List?> loadAccountImage(int id) async {
    try {
      return await _apiClient.accountImage(id);
    } on Object {
      return null;
    }
  }

  Future<String?> createTransaction(Map<String, dynamic> fields) async =>
      (await createTransactionWithId(fields)).error;

  /// Wie [createTransaction], gibt aber auch die Nummer des neuen Umsatzes
  /// zurück, etwa um gleich einen Beleg anzuhängen.
  Future<({int? id, String? error})> createTransactionWithId(
    Map<String, dynamic> fields,
  ) async {
    int? id;
    final error = await _write(() async {
      final response = await _apiClient.createTransaction(fields);
      final transaction = response['transaction'];
      if (transaction is Map && transaction['id'] is int) {
        id = transaction['id'] as int;
      }
      return response;
    });
    return (id: error == null ? id : null, error: error);
  }

  /// Nach einer Kategorieänderung wendet der Server sie auf ähnliche Umsätze an;
  /// [lastAlsoChanged] sagt, wie viele der letzten Änderung gefolgt sind.
  Future<String?> updateTransaction(int id, Map<String, dynamic> changes) {
    _lastAlsoChanged = 0;
    return _write(() async {
      final response = await _apiClient.updateTransaction(id, changes);
      final count = response['also_changed'];
      _lastAlsoChanged = count is int ? count : 0;
      return response;
    });
  }

  /// Übernimmt die Vorschläge in „Zuordnen“ für [ids]. Gibt die Meldung bei
  /// einem Fehler zurück, sonst wie viele Buchungen jetzt eine Kategorie haben.
  Future<({String? error, int sorted})> acceptTriageSuggestions(
    List<int> ids,
  ) async {
    var sorted = 0;
    final error = await _write(() async {
      final response = await _apiClient.acceptTriageSuggestions(ids);
      final changed = response['changed'];
      final also = response['also_changed'];
      sorted = (changed is int ? changed : 0) + (also is int ? also : 0);
      return response;
    }, capability: triageAcceptCapability);
    return (error: error, sorted: error == null ? sorted : 0);
  }

  int get lastAlsoChanged => _lastAlsoChanged;
  int _lastAlsoChanged = 0;

  Future<String?> deleteTransaction(int id) =>
      _write(() => _apiClient.deleteTransaction(id));

  /// Ändert einen Vertrag und lädt die Vertragsliste neu. Gibt bei Erfolg null
  /// zurück, sonst die anzuzeigende Meldung.
  Future<String?> updateContract(
    String key,
    Map<String, dynamic> changes,
  ) async {
    final error = await _write(
      () => _apiClient.updateContract(key, changes),
      capability: contractCapability,
    );
    if (error == null) await loadContracts();
    return error;
  }

  /// Legt einen Eintrag (etwa ein Einkommen) von Hand an und lädt die Liste neu.
  /// Gibt bei Erfolg null zurück, sonst die anzuzeigende Meldung.
  Future<String?> createContract(Map<String, dynamic> fields) async {
    final error = await _write(
      () => _apiClient.createContract(fields),
      capability: incomeCapability,
    );
    if (error == null) await loadContracts();
    return error;
  }

  /// Löscht einen selbst angelegten Eintrag oder blendet einen erkannten aus.
  Future<String?> deleteContract(String key) async {
    final error = await _write(
      () => _apiClient.deleteContract(key),
      capability: incomeCapability,
    );
    if (error == null) await loadContracts();
    return error;
  }

  /// Holt das Kündigungsschreiben. Entweder das Schreiben oder die anzuzeigende
  /// Meldung ist gesetzt. Auf dem Server wird nichts gespeichert.
  Future<({Map<String, dynamic>? letter, String? error})> contractLetter(
    String key, {
    String mode = 'ordentlich',
    String? date,
  }) async {
    if (_session == null) {
      return (
        letter: null,
        error: describeMobileError(const MobileSessionExpiredException()),
      );
    }
    if (!canEditContracts) {
      return (
        letter: null,
        error:
            'Der Server kann noch keine Kündigungsschreiben liefern. '
            'Bitte aktualisiere den Kassensturz-Server.',
      );
    }
    try {
      final letter = await _apiClient.contractLetter(
        key,
        mode: mode,
        date: date,
      );
      return (letter: letter, error: null);
    } catch (error) {
      _unreachable = isConnectivityFailure(error);
      await _clearLocalSessionIfExpired(error);
      _notifyIfMounted();
      return (letter: null, error: describeMobileError(error));
    }
  }

  /// Belege eines Umsatzes. Entweder die Liste oder die Meldung ist gesetzt.
  Future<({List<ServerReceipt> items, int max, String? error})> loadReceipts(
    int transactionId,
  ) async {
    try {
      final response = await _apiClient.receipts(transactionId);
      final max = response['max'];
      return (
        items: ServerReceipt.listFrom(response),
        max: max is int ? max : 10,
        error: null,
      );
    } catch (error) {
      return (
        items: const <ServerReceipt>[],
        max: 10,
        error: await _describeFailure(error),
      );
    }
  }

  /// Hängt eine Datei an einen Umsatz. Gibt bei Erfolg null zurück, sonst
  /// die anzuzeigende Meldung. Auf dem Gerät bleibt nichts.
  Future<String?> addReceipt(
    int transactionId,
    String filename,
    Uint8List bytes,
  ) async {
    try {
      await _apiClient.uploadReceipt(transactionId, filename, bytes);
      return null;
    } catch (error) {
      return _describeFailure(error);
    }
  }

  /// Schickt einen Kontoauszug an den Server und lädt danach die Zahlen neu.
  /// Auf dem Gerät bleibt nichts.
  Future<({Map<String, dynamic>? result, String? error})> importStatement(
    String filename,
    Uint8List bytes, {
    int? accountId,
  }) async {
    try {
      final result = await _apiClient.importStatement(
        filename,
        bytes,
        accountId: accountId,
      );
      if (result['status'] != 'choose_account') await loadFinancialData();
      return (result: result, error: null);
    } catch (error) {
      return (result: null, error: await _describeFailure(error));
    }
  }

  Future<String?> deleteReceipt(int receiptId) async {
    try {
      await _apiClient.deleteReceipt(receiptId);
      return null;
    } catch (error) {
      return _describeFailure(error);
    }
  }

  /// Wie eine Ausgabe mit dem Haushalt geteilt ist.
  Future<({Map<String, dynamic>? share, String? error})> loadShare(
    int id,
  ) async {
    try {
      return (share: await _apiClient.transactionShare(id), error: null);
    } catch (error) {
      return (share: null, error: await _describeFailure(error));
    }
  }

  /// Geteilte Ausgaben dieser Person, was offen ist, und die Zahlungen.
  Future<({Map<String, dynamic>? data, String? error})> loadSharing() async {
    try {
      return (data: await _read(_apiClient.householdSharing), error: null);
    } catch (error) {
      return (data: null, error: await _describeFailure(error));
    }
  }

  /// Hält fest, dass diese Person jemandem etwas zurückgezahlt hat. Null, wenn es geklappt hat.
  Future<String?> addSettlement(int toPersonId, int cents, String note) async {
    try {
      await _apiClient.addSettlement(toPersonId, cents, note);
      return null;
    } catch (error) {
      return _describeFailure(error);
    }
  }

  /// Teilt eine Ausgabe mit dem Haushalt oder nimmt das zurück.
  Future<({Map<String, dynamic>? share, String? error})> setShare(
    int id, {
    required bool shared,
  }) async {
    try {
      final share = await _apiClient.setTransactionShare(id, shared: shared);
      return (share: share, error: null);
    } catch (error) {
      return (share: null, error: await _describeFailure(error));
    }
  }

  /// Die Datei eines Belegs, nur im Speicher gehalten, solange sie angezeigt wird.
  Future<({Uint8List? bytes, String? error})> receiptBytes(
    int receiptId,
  ) async {
    try {
      return (bytes: await _apiClient.receiptBytes(receiptId), error: null);
    } catch (error) {
      return (bytes: null, error: await _describeFailure(error));
    }
  }

  /// Ein Bericht als PDF für [period] (JJJJ-MM oder JJJJ), mit dem Teilfilter der
  /// Auswertung, wenn der Server ihn anbietet.
  Future<({Uint8List? bytes, String? error})> reportBytes({
    required String kind,
    required String period,
  }) async {
    try {
      final bytes = await _apiClient.reportBytes(
        kind: kind,
        period: period,
        part: canFilterParts ? viewPart : null,
      );
      return (bytes: bytes, error: null);
    } catch (error) {
      return (bytes: null, error: await _describeFailure(error));
    }
  }

  Future<String> _describeFailure(Object error) async {
    _unreachable = isConnectivityFailure(error);
    await _clearLocalSessionIfExpired(error);
    _notifyIfMounted();
    return describeMobileError(error);
  }

  bool get canShowEveryday =>
      _capabilities.contains(everydayCapability) && !isReadOnly;
  bool get canDismissHints =>
      _capabilities.contains(hintsCapability) && !isReadOnly;
  bool get canEditPlans =>
      _capabilities.contains(plansEditCapability) && !isReadOnly;
  bool get canResetCategory =>
      _capabilities.contains(resetCapability) && !isReadOnly;
  bool get canManageProjects =>
      _capabilities.contains(projectsManageCapability) && !isReadOnly;

  /// Ob sich eine geplante Zahlung antippen und ändern lässt (Kassensturz 0.3.208).
  bool get canEditUpcoming =>
      _capabilities.contains(upcomingEditCapability) && !isReadOnly;
  bool get canAssignContract =>
      _capabilities.contains(contractsAssignCapability) && !isReadOnly;

  /// Ob sich aus einer Buchung ein Vertrag anlegen lässt (Kassensturz 0.3.218).
  bool get canCreateContractFromTransaction =>
      _capabilities.contains(contractFromTransactionCapability) && !isReadOnly;

  /// Ob langes Drücken eine Kategorie für alle Buchungen eines Empfängers setzt.
  bool get canAssignPayee =>
      _capabilities.contains(payeeCategoryCapability) && !isReadOnly;
  bool get canLinkCharging =>
      _capabilities.contains(chargingLinkCapability) && !isReadOnly;

  bool get canEditSettings =>
      _capabilities.contains(settingsCapability) && !isReadOnly;
  bool get canManagePersons =>
      _capabilities.contains(personsCapability) && !isReadOnly;
  bool get canManageCalendar =>
      _capabilities.contains(calendarCapability) && !isReadOnly;
  bool get canManageDevices =>
      _capabilities.contains(devicesCapability) && !isReadOnly;
  bool get canExport => _capabilities.contains(exportCapability) && !isReadOnly;
  bool get canCheckBackups =>
      _capabilities.contains(healthCheckCapability) && !isReadOnly;

  /// Vertragsdaten, Kündigungsvorgänge und Anbieterrecherche wie im Web.
  bool get canManageContracts =>
      _capabilities.contains(contractsManageCapability) && !isReadOnly;

  /// Konto löschen, ausgeblendete Konten wieder einblenden.
  bool get canDeleteAccounts =>
      _capabilities.contains(accountsDeleteCapability) && !isReadOnly;

  /// Eingangsordner auf dem Server ansehen und abarbeiten.
  bool get canUseInbox =>
      _capabilities.contains(inboxCapability) && !isReadOnly;

  /// Unbekannte Dateien mit eigener Spaltenzuordnung importieren.
  bool get canMapImport =>
      _capabilities.contains(importMappingCapability) && !isReadOnly;

  /// Neue Bank über Open Banking verbinden und Verbindungen trennen.
  bool get canConnectBanks =>
      _capabilities.contains(banksConnectCapability) && !isReadOnly;

  /// Umstieg von Finanzguru: Export zuordnen, abgleichen, übernehmen.
  bool get canMoveFromFinanzguru =>
      _capabilities.contains(finanzguruCapability) && !isReadOnly;

  /// Ob es in der Verwaltung „Konten & Import“ gibt.
  bool get canManageImports =>
      canDeleteAccounts ||
      canUseInbox ||
      canMapImport ||
      canConnectBanks ||
      canMoveFromFinanzguru;

  /// Liest eine Datei für die Spaltenzuordnung.
  Future<({Map<String, dynamic>? data, String? error})> analyzeImport(
    String filename,
    Uint8List bytes,
  ) async {
    try {
      return (
        data: await _apiClient.analyzeImport(filename, bytes),
        error: null,
      );
    } catch (error) {
      return (data: null, error: await _describeFailure(error));
    }
  }

  /// Ob es in der App eine Verwaltung wie im Web gibt.
  bool get canAdminister =>
      canEditSettings ||
      canManagePersons ||
      canManageCalendar ||
      canManageDevices ||
      canExport ||
      canCheckBackups ||
      canManageImports;

  /// Ein Aufruf an den Server für Seiten ohne eigene Methode: Antwort oder Meldung.
  /// Schreibt er etwas ([reload]), lädt die App danach die Zahlen neu.
  Future<({Map<String, dynamic>? data, String? error})> request(
    String method,
    String path, {
    Map<String, String>? query,
    Map<String, dynamic>? body,
    bool reload = false,
  }) async {
    if (_session == null) {
      return (
        data: null,
        error: describeMobileError(const MobileSessionExpiredException()),
      );
    }
    try {
      final data = method == 'GET'
          ? await _read(() => _apiClient.call(method, path, query: query))
          : await _apiClient.call(method, path, query: query, body: body);
      if (reload) await loadFinancialData();
      return (data: data, error: null);
    } catch (error) {
      return (data: null, error: await _describeFailure(error));
    }
  }

  /// Die Buchungen als CSV-Datei, wie im Web unter „Daten“.
  Future<({Uint8List? bytes, String? error})> exportCsv() async {
    try {
      return (bytes: await _apiClient.exportCsv(), error: null);
    } catch (error) {
      return (bytes: null, error: await _describeFailure(error));
    }
  }

  /// Setzt das Monatsbudget einer Kategorie oder entfernt es mit null. Gibt bei Erfolg
  /// null zurück, sonst die anzuzeigende Meldung.
  Future<String?> setBudget(
    int categoryId,
    int? limitCents, {
    bool own = false,
  }) => _write(
    () => _apiClient.setBudget(categoryId, limitCents, own: own),
    capability: own ? ownBudgetCapability : budgetCapability,
  );

  /// Teilt die Budgets nach der Vorlage [template] auf (z. B. 'ausgewogen').
  Future<String?> applyBudgetStrategy(
    String template, {
    bool keepFixed = true,
  }) => _write(
    () => _apiClient.budgetStrategyPlan(
      template,
      apply: true,
      keepFixed: keepFixed,
    ),
    capability: strategyCapability,
  );

  /// Setzt ein Budget als Anteil am Einkommen (Hundertstel Prozent).
  Future<String?> setBudgetShare(int categoryId, int shareBp) => _write(
    () => _apiClient.setBudgetShare(categoryId, shareBp),
    capability: budgetCapability,
  );

  /// Liest etwas einmal, mit einem neuen Versuch bei einem Netzaussetzer; der Fehler ist
  /// die anzuzeigende Meldung.
  Future<({Map<String, dynamic>? data, String? error})> readOnce(
    Future<Map<String, dynamic>> Function(MobileApiClient api) call,
  ) async {
    try {
      return (data: await _read(() => call(_apiClient)), error: null);
    } catch (error) {
      return (data: null, error: await _describeFailure(error));
    }
  }

  /// Löst einen Empfänger aus seiner Gruppe ähnlicher Namen ([separate]) oder
  /// fasst ihn wieder zusammen. Null, wenn es geklappt hat.
  Future<String?> separatePayee(String name, {required bool separate}) =>
      _write(
        () => _apiClient.separatePayee(name, separate: separate),
        capability: payeeGroupCapability,
      );

  /// Legt einen Umsatz in ein Projekt oder nimmt ihn heraus. Null, wenn es geklappt hat.
  Future<String?> setTransactionProject(int transactionId, int? projectId) =>
      _write(
        () => _apiClient.setTransactionProject(transactionId, projectId),
        capability: projectsCapability,
      );

  /// Ordnet einen Umsatz einem Vertrag zu, mit [series] auch alle ähnlichen.
  /// Null, wenn es geklappt hat.
  Future<String?> setTransactionContract(
    int transactionId,
    String? contractKey, {
    bool series = false,
  }) => _write(
    () => _apiClient.setTransactionContract(
      transactionId,
      contractKey,
      series: series,
    ),
    capability: contractsAssignCapability,
  );

  /// Legt aus einer Buchung einen Vertrag an und lädt die Verträge neu. Null,
  /// wenn es geklappt hat.
  Future<String?> createContractFromTransaction(
    int transactionId,
    Map<String, dynamic> fields,
  ) async {
    final error = await _write(
      () => _apiClient.createContractFromTransaction(transactionId, fields),
      capability: contractFromTransactionCapability,
    );
    if (error == null) await loadContracts();
    return error;
  }

  /// Ordnet mehrere Buchungen einer Kategorie oder einem Projekt zu (siehe
  /// [MobileApiClient.bulkUpdateTransactions]). Null bei Erfolg, sonst die Meldung.
  Future<String?> bulkUpdateTransactions(
    List<int> ids, {
    int? categoryId,
    ({int? id})? project,
  }) => _write(
    () => _apiClient.bulkUpdateTransactions(
      ids,
      categoryId: categoryId,
      project: project,
    ),
    capability: bulkCapability,
  );

  /// Legt eine Regel an, schaltet sie um oder löscht sie. Gibt die Meldung
  /// bei einem Fehler zurück und sonst, wie viele Buchungen der Server danach
  /// neu zugeordnet hat.
  Future<({String? error, int recategorized})> changeRule(
    Future<Map<String, dynamic>> Function(MobileApiClient api) call,
  ) async {
    var count = 0;
    final error = await _write(() async {
      final response = await call(_apiClient);
      final value = response['recategorized'];
      count = value is int ? value : 0;
      return response;
    }, capability: rulesCapability);
    return (error: error, recategorized: error == null ? count : 0);
  }

  /// Wie eine Buchung auf Kategorien verteilt ist.
  Future<({Map<String, dynamic>? data, String? error})> loadSplits(
    int id,
  ) async {
    try {
      return (data: await _apiClient.transactionSplits(id), error: null);
    } catch (error) {
      return (data: null, error: await _describeFailure(error));
    }
  }

  /// Verteilt eine Buchung auf Kategorien. Gibt die neue Aufteilung zurück
  /// oder die Meldung, warum es nicht ging.
  Future<({Map<String, dynamic>? data, String? error})> saveSplits(
    int id,
    List<({int categoryId, int amountCents})> parts,
  ) async {
    Map<String, dynamic>? data;
    final error = await _write(() async {
      data = await _apiClient.setTransactionSplits(id, parts);
      return data;
    }, capability: splitCapability);
    return (data: error == null ? data : null, error: error);
  }

  /// Blendet eine geprüfte Auffälligkeit aus. Null, wenn es geklappt hat, sonst die Meldung.
  Future<String?> acknowledgeAlert(String key) => _write(
    () => _apiClient.acknowledgeAlert(key),
    capability: plansCapability,
  );

  /// Ob die App Positionen eines Depots zeigt (Wertpapiere, ETFs, Krypto).
  bool get canShowHoldings => _capabilities.contains(holdingsCapability);

  /// Ob sich Positionen auf diesem Handy anlegen, ändern und löschen lassen.
  bool get canEditHoldings => canShowHoldings && !isReadOnly;

  /// Legt eine Position von Hand an. Null, wenn es geklappt hat.
  Future<String?> addHolding(int accountId, Map<String, dynamic> fields) =>
      _write(
        () => _apiClient.addHolding(accountId, fields),
        capability: holdingsCapability,
      );

  /// Ändert Stückzahl oder Einstand einer Position. Null, wenn es geklappt hat.
  Future<String?> updateHolding(int id, Map<String, dynamic> changes) => _write(
    () => _apiClient.updateHolding(id, changes),
    capability: holdingsCapability,
  );

  Future<String?> deleteHolding(int id) => _write(
    () => _apiClient.deleteHolding(id),
    capability: holdingsCapability,
  );

  /// Holt die Kurse jetzt. Null, wenn es geklappt hat.
  Future<String?> refreshHoldingPrices() =>
      _write(_apiClient.refreshHoldingPrices, capability: holdingsCapability);

  /// Setzt die Abweichung des Kontostands eines Kontos zurück. Null, wenn es geklappt hat.
  Future<String?> resetBalanceCheck(int accountId) => _write(
    () => _apiClient.resetBalanceCheck(accountId),
    capability: driftCapability,
  );

  /// Plant eine einmalige Ausgabe auf einem Konto, das diese Person sieht.
  Future<String?> createPlanned({
    required String label,
    required int cents,
    required String dueDate,
    required int accountId,
  }) => _write(
    () => _apiClient.createPlanned(
      label: label,
      cents: cents,
      dueDate: dueDate,
      accountId: accountId,
    ),
    capability: plansCapability,
  );

  /// Hält fest, dass für eine Ausgabe Geld zurückkommt.
  Future<String?> createExpected(int transactionId, int cents) => _write(
    () => _apiClient.createExpected(transactionId, cents),
    capability: plansCapability,
  );

  /// Hakt eine geplante Ausgabe oder eine erwartete Einnahme ab oder streicht sie.
  Future<String?> settlePlan(String kind, int id, String action) => _write(
    () => _apiClient.settlePlan(kind, id, action),
    capability: plansCapability,
  );

  /// Schreibende Aufrufe werden nie automatisch wiederholt. Nach Erfolg werden alle
  /// Ansichten neu geladen, damit Salden und Listen zeigen, was der Server gespeichert hat.
  Future<String?> _write(
    Future<Object?> Function() call, {
    String capability = writeCapability,
  }) async {
    if (_session == null) {
      return describeMobileError(const MobileSessionExpiredException());
    }
    if (!_capabilities.contains(capability)) {
      return 'Der Server unterstützt das Speichern noch nicht. '
          'Bitte aktualisiere den Kassensturz-Server.';
    }
    try {
      await call();
    } catch (error) {
      _unreachable = isConnectivityFailure(error);
      await _clearLocalSessionIfExpired(error);
      _notifyIfMounted();
      return describeMobileError(error);
    }
    await _synchronize();
    return null;
  }

  Future<void> _recordReadFailure(Object error) async {
    _unreachable = isConnectivityFailure(error);
    _financeError = describeMobileError(error);
    await _clearLocalSessionIfExpired(error);
  }

  Future<void> _clearLocalSessionIfExpired(Object error) async {
    if (error is! MobileSessionExpiredException) return;
    _session = await _apiClient.loadSession();
    if (_session == null) {
      _forgetServerData();
      _statusMessage = describeMobileError(error);
    }
  }

  void _forgetServerData() {
    _rewards = null;
    _overview = null;
    _transactionPage = null;
    _financeError = null;
    _unreachable = false;
    _lastSyncAt = null;
    _capabilities = const {};
    _serverVersion = null;
    _readOnly = false;
    _accounts = const [];
    _categories = const [];
    _contracts = const [];
    _contractsError = null;
    _filterAccountId = null;
    _filterCategoryId = null;
    _filterSearch = '';
    _filterKind = null;
    _filterMonth = null;
    _viewPart = null;
    _statsMonth = null;
    _stats = null;
    _statsError = null;
  }

  @override
  void dispose() {
    _disposed = true;
    _apiClient.close();
    super.dispose();
  }
}
