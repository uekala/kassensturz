import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/formatting.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/networking/mobile_models.dart';
import '../../core/widgets/klar_widgets.dart';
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
  @override
  void initState() {
    super.initState();
    // Das Laden benachrichtigt die Zuhörer sofort; warten, bis dieser Build fertig ist.
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) widget.controller.loadContracts();
    });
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
          onRefresh: controller.loadContracts,
          child: ListView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
            children: [
              AmountHeadline(
                label: 'Fixkosten pro Monat',
                amount: formatEuro(monthly.abs() / 100),
                note: '${contracts.length} laufende Verträge',
                size: 40,
              ),
              const SizedBox(height: 18),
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
                for (var index = 0; index < contracts.length; index++) ...[
                  if (index > 0) const Divider(height: 1),
                  _ContractRow(
                    contract: contracts[index],
                    nextDue: _date(contracts[index].nextDue),
                    deadline: _date(contracts[index].cancellationDeadline),
                    onTap: controller.canEditContracts
                        ? () => showContractSheet(
                            context,
                            controller: controller,
                            contract: contracts[index],
                          )
                        : null,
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
    required this.nextDue,
    required this.deadline,
    this.onTap,
  });

  final ServerContract contract;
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
      // Nur was Aufmerksamkeit braucht: „neu“ stand sonst an jedem erkannten
      // Vertrag.
      badge: (contract.priceChangeCents ?? 0) < 0 ? 'teurer' : null,
      onTap: onTap,
    );
  }
}
