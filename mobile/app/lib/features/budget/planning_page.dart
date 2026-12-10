import 'package:material_ui/material_ui.dart';

import '../../core/networking/mobile_connection_controller.dart';
import '../more/contracts_page.dart';
import 'income_page.dart';

/// Budgets, Verträge und Einkommen hinter einem Tab.
class PlanningPage extends StatefulWidget {
  const PlanningPage({
    required this.controller,
    required this.budgets,
    super.key,
  });

  final MobileConnectionController controller;
  final Widget budgets;

  @override
  State<PlanningPage> createState() => _PlanningPageState();
}

class _PlanningPageState extends State<PlanningPage> {
  /// 0 Budgets, 1 Verträge, 2 Einkommen.
  int _shown = 0;

  /// Verträge und Einkommen werden beim ersten Öffnen vom Server geladen.
  final Set<int> _opened = {0};

  void _select(Set<int> selection) {
    setState(() {
      _shown = selection.first;
      _opened.add(_shown);
    });
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(20, 4, 20, 10),
          child: SizedBox(
            width: double.infinity,
            child: SegmentedButton<int>(
              showSelectedIcon: false,
              segments: const [
                ButtonSegment(value: 0, label: Text('Budgets')),
                ButtonSegment(value: 1, label: Text('Verträge')),
                ButtonSegment(value: 2, label: Text('Einkommen')),
              ],
              selected: {_shown},
              onSelectionChanged: _select,
            ),
          ),
        ),
        Expanded(
          child: IndexedStack(
            index: _shown,
            children: [
              widget.budgets,
              if (_opened.contains(1))
                _Contracts(controller: widget.controller)
              else
                const SizedBox.shrink(),
              if (_opened.contains(2))
                _Contracts(controller: widget.controller, income: true)
              else
                const SizedBox.shrink(),
            ],
          ),
        ),
      ],
    );
  }
}

class _Contracts extends StatelessWidget {
  const _Contracts({required this.controller, this.income = false});

  final MobileConnectionController controller;

  /// Einkommen statt Verträgen zeigen.
  final bool income;

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: controller,
      builder: (context, _) {
        final what = income ? 'Einkommen' : 'Verträge';
        if (!controller.isConnected) {
          return _Notice(
            '$what siehst du, sobald die App mit deinem Server '
            'verbunden ist.',
          );
        }
        if (controller.isReadOnly) {
          return _Notice('$what sehen nur die Erwachsenen im Haushalt.');
        }
        if (!controller.canWriteTransactions) {
          return _Notice(
            'Bitte aktualisiere Kassensturz in Home Assistant, um $what '
            'zu sehen.',
          );
        }
        return income
            ? IncomeView(controller: controller)
            : ContractsView(controller: controller);
      },
    );
  }
}

class _Notice extends StatelessWidget {
  const _Notice(this.message);

  final String message;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.all(28),
      child: Text(
        message,
        textAlign: TextAlign.center,
        style: Theme.of(context).textTheme.bodyMedium,
      ),
    );
  }
}
