import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/design/category_icons.dart';
import '../../core/formatting.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/networking/mobile_models.dart';
import '../../core/widgets/klar_widgets.dart';
import '../budget/month_history.dart';
import 'contract_detail_page.dart';
import 'contract_sheet.dart';

/// Liste der Verträge, die der Server erkannt oder der Nutzer eingetragen hat. Mit
/// einem aktuellen Server öffnet ein Tippen Einzelheiten, Aktionen und das Kündigungsschreiben.
/// Lädt sie, wenn sie zum ersten Mal gezeigt wird.
class ContractsView extends StatefulWidget {
  const ContractsView({required this.controller, super.key});

  final MobileConnectionController controller;

  @override
  State<ContractsView> createState() => _ContractsViewState();
}

class _ContractsViewState extends State<ContractsView> {
  List<Map<String, dynamic>> _pending = const [];
  Map<String, dynamic>? _history;

  @override
  void initState() {
    super.initState();
    // Das Laden benachrichtigt die Zuhörer sofort; warten, bis dieser Build fertig ist.
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) _refresh();
    });
  }

  Future<void> _refresh() => Future.wait([_loadContracts(), _loadHistory()]);

  /// Fehlt der Verlauf, etwa bei einem Netzaussetzer, bleibt der letzte stehen.
  Future<void> _loadHistory() async {
    if (!widget.controller.canShowPlanningHistory) return;
    final result = await widget.controller.readOnce(
      (api) => api.contractHistory(),
    );
    if (mounted && result.data != null) setState(() => _history = result.data);
  }

  Future<void> _openSheet(ServerContract contract) async {
    await showContractSheet(
      context,
      controller: widget.controller,
      contract: contract,
    );
    // Ein ausgeblendeter Vertrag fehlt auch im Verlauf.
    if (mounted) await _loadHistory();
  }

  Future<void> _loadContracts() async {
    final controller = widget.controller;
    await controller.loadContracts();
    if (!controller.canManageContracts) return;
    final result = await controller.request(
      'GET',
      '/api/v1/cancellations/pending',
    );
    final items = result.data?['items'];
    if (!mounted) return;
    setState(
      () => _pending = items is List
          ? items.whereType<Map>().map(Map<String, dynamic>.from).toList()
          : const [],
    );
  }

  Future<void> _open(Widget page) async {
    await Navigator.of(
      context,
    ).push(MaterialPageRoute<void>(builder: (_) => page));
    if (mounted) await _refresh();
  }

  static String _date(String? value) {
    final date = value == null ? null : DateTime.tryParse(value);
    if (date == null) return '';
    return formatDate(date);
  }

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    return AnimatedBuilder(
      animation: widget.controller,
      builder: (context, _) {
        final controller = widget.controller;
        // Einkommen stehen im eigenen Bereich, sobald der Server sie dort führt.
        final contracts = controller.contracts
            .where(
              (contract) =>
                  contract.running &&
                  !(controller.canEditIncomes && contract.isIncome),
            )
            .toList();
        final monthly = contracts
            .where((contract) => contract.kind == 'expense')
            .fold<int>(0, (sum, contract) => sum + contract.monthlyCents);
        return RefreshIndicator(
          onRefresh: _refresh,
          child: ListView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
            children: [
              HeroCard(
                label: 'Fixkosten pro Monat',
                amount: formatEuro(monthly.abs() / 100),
                note: '${contracts.length} laufende Verträge',
                size: 40,
              ),
              const SizedBox(height: 18),
              if (_history != null)
                MonthHistory(
                  data: _history!,
                  hint:
                      'Der Verlauf erscheint ab dem zweiten Monat mit einer '
                      'Abbuchung.',
                ),
              if (_pending.isNotEmpty) ...[
                SectionTitle('Offene Kündigungen (${_pending.length})'),
                const SizedBox(height: 10),
                ListCard(
                  children: [
                    for (final event in _pending)
                      EntryRow(
                        title: '${event['contract_name'] ?? 'Vertrag'}',
                        detail:
                            cancellationStates[event['status']] ??
                            '${event['status']}',
                        amount: '',
                        badge: 'offen',
                        onTap: () => _open(
                          ContractDetailPage(
                            controller: controller,
                            contractKey: '${event['contract_key']}',
                            name: '${event['contract_name'] ?? 'Vertrag'}',
                          ),
                        ),
                      ),
                  ],
                ),
                const SizedBox(height: 18),
              ],
              if (controller.contractsError != null) ...[
                Text(
                  controller.contractsError!,
                  style: textTheme.bodySmall?.copyWith(color: klar.warn),
                ),
                const SizedBox(height: 10),
              ],
              if (controller.contractsLoading && contracts.isEmpty)
                const Padding(
                  padding: EdgeInsets.all(28),
                  child: Center(child: CircularProgressIndicator()),
                )
              else if (contracts.isEmpty)
                const QuietMessage('Der Server kennt noch keine Verträge.')
              else
                ListCard(
                  children: [
                    for (var index = 0; index < contracts.length; index++)
                      _ContractRow(
                        contract: contracts[index],
                        icon: controller.iconOfCategory(
                          id: controller.categories
                              .where(
                                (c) => c.name == contracts[index].categoryName,
                              )
                              .firstOrNull
                              ?.id,
                          name: contracts[index].categoryName,
                        ),
                        nextDue: _date(contracts[index].nextDue),
                        deadline: _date(contracts[index].cancellationDeadline),
                        onTap: controller.canEditContracts
                            ? () => _openSheet(contracts[index])
                            : null,
                      ),
                  ],
                ),
              if (controller.canManageContracts) ...[
                const SizedBox(height: 12),
                SoftButton(
                  icon: Icons.visibility_off_outlined,
                  onPressed: () =>
                      _open(HiddenContractsPage(controller: controller)),
                  label: 'Ausgeblendete Zahlungen',
                ),
              ],
            ],
          ),
        );
      },
    );
  }
}

class _ContractRow extends StatelessWidget {
  const _ContractRow({
    required this.contract,
    required this.icon,
    required this.nextDue,
    required this.deadline,
    this.onTap,
  });

  final ServerContract contract;
  final IconData? icon;
  final String nextDue;
  final String deadline;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final interval = contract.interval ?? '';
    final details = <String>[
      // Die Kategorie steht im Vertrag selbst; die Zeile bleibt kurz.
      if (interval.isNotEmpty) interval,
      if (nextDue.isNotEmpty) 'nächste am $nextDue',
      if (deadline.isNotEmpty) 'kündbar bis $deadline',
    ].join(' · ');
    return EntryRow(
      title: contract.name,
      detail: details.isEmpty ? 'Vertrag' : details,
      amount: formatSignedEuro(contract.amountCents / 100),
      positive: contract.amountCents > 0,
      icon: icon,
      // Nur was Aufmerksamkeit braucht: „neu“ stand sonst an jedem erkannten
      // Vertrag.
      badge: (contract.priceChangeCents ?? 0) < 0 ? 'teurer' : null,
      onTap: onTap,
    );
  }
}
