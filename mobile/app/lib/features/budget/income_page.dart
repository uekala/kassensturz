import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/formatting.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/networking/mobile_models.dart';
import '../../core/widgets/klar_widgets.dart';
import 'month_history.dart';

/// Alle regelmäßigen Eingänge: zweiter Arbeitgeber, Nebenjob, Rente. Einer ist das
/// Hauptgehalt, nach ihm richtet sich „bis zum nächsten Gehalt“. Die anderen zählen
/// in der Prognose als feste Einnahme mit.
class IncomeView extends StatefulWidget {
  const IncomeView({required this.controller, super.key});

  final MobileConnectionController controller;

  @override
  State<IncomeView> createState() => _IncomeViewState();
}

class _IncomeViewState extends State<IncomeView> {
  Map<String, dynamic>? _history;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) _load();
    });
  }

  Future<void> _load() =>
      Future.wait([widget.controller.loadContracts(), _loadHistory()]);

  /// Fehlt der Verlauf, etwa bei einem Netzaussetzer, bleibt der letzte stehen.
  Future<void> _loadHistory() async {
    if (!widget.controller.canShowIncomeHistory) return;
    final result = await widget.controller.readOnce(
      (api) => api.incomeHistory(),
    );
    if (mounted && result.data != null) setState(() => _history = result.data);
  }

  Future<void> _openSheet({ServerContract? income}) async {
    await showIncomeSheet(
      context,
      controller: widget.controller,
      income: income,
    );
    // Ein ausgeblendeter oder neuer Eingang ändert auch den Verlauf.
    if (mounted) await _loadHistory();
  }

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    return AnimatedBuilder(
      animation: widget.controller,
      builder: (context, _) {
        final controller = widget.controller;
        final incomes =
            controller.contracts
                .where((contract) => contract.isIncome && contract.running)
                .toList()
              ..sort((a, b) {
                if (a.mainIncome != b.mainIncome) return a.mainIncome ? -1 : 1;
                return b.monthlyCents.compareTo(a.monthlyCents);
              });
        final monthly = incomes.fold<int>(
          0,
          (sum, income) => sum + income.monthlyCents,
        );
        final canEdit = controller.canEditIncomes;
        return RefreshIndicator(
          onRefresh: _load,
          child: ListView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
            children: [
              HeroCard(
                label: 'Einkommen pro Monat',
                amount: formatEuro(monthly / 100),
                note: incomes.length == 1
                    ? '1 regelmäßiger Eingang'
                    : '${incomes.length} regelmäßige Eingänge',
                size: 40,
              ),
              const SizedBox(height: 18),
              if (_history != null)
                MonthHistory(
                  data: _history!,
                  hint:
                      'Der Verlauf erscheint ab dem zweiten Monat mit einem '
                      'Eingang.',
                ),
              if (controller.contractsError != null) ...[
                Text(
                  controller.contractsError!,
                  style: textTheme.bodySmall?.copyWith(color: klar.warn),
                ),
                const SizedBox(height: 10),
              ],
              if (controller.contractsLoading && incomes.isEmpty)
                const Padding(
                  padding: EdgeInsets.all(28),
                  child: Center(child: CircularProgressIndicator()),
                )
              else if (incomes.isEmpty)
                const QuietMessage(
                  'Noch kein regelmäßiger Eingang erkannt. Ein Gehalt ist '
                  'nach zwei Monaten da, oder du trägst es selbst ein.',
                )
              else
                ListCard(
                  children: [
                    for (var index = 0; index < incomes.length; index++)
                      EntryRow(
                        title: incomes[index].name,
                        detail: _detail(incomes[index]),
                        amount: formatSignedEuro(
                          incomes[index].amountCents / 100,
                        ),
                        positive: true,
                        badge: incomes[index].mainIncome ? 'Hauptgehalt' : null,
                        onTap: canEdit
                            ? () => _openSheet(income: incomes[index])
                            : null,
                      ),
                  ],
                ),
              const SizedBox(height: 18),
              if (canEdit)
                OutlinedButton.icon(
                  onPressed: _openSheet,
                  icon: const Icon(Icons.add_rounded),
                  label: const Text('Einkommen eintragen'),
                )
              else
                Text(
                  'Um Einkommen selbst einzutragen, aktualisiere den '
                  'Kassensturz-Server.',
                  style: textTheme.bodySmall,
                ),
            ],
          ),
        );
      },
    );
  }

  static String _detail(ServerContract income) {
    final next = income.nextDue == null
        ? null
        : DateTime.tryParse(income.nextDue!);
    return [
      if (income.interval != null) income.interval!,
      if (next != null) 'nächster am ${formatDate(next)}',
      if (income.accountName != null) income.accountName!,
    ].join(' · ');
  }
}

/// Einzelheiten und Aktionen eines Eingangs, oder ein neuer, wenn [income] fehlt.
Future<void> showIncomeSheet(
  BuildContext context, {
  required MobileConnectionController controller,
  ServerContract? income,
}) => showModalBottomSheet<void>(
  context: context,
  isScrollControlled: true,
  showDragHandle: true,
  builder: (context) => Padding(
    padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
    child: IncomeSheet(controller: controller, income: income),
  ),
);

class IncomeSheet extends StatefulWidget {
  const IncomeSheet({required this.controller, this.income, super.key});

  final MobileConnectionController controller;
  final ServerContract? income;

  @override
  State<IncomeSheet> createState() => _IncomeSheetState();
}

class _IncomeSheetState extends State<IncomeSheet> {
  late final TextEditingController _name;
  late final TextEditingController _amount;
  late final TextEditingController _pattern;
  DateTime? _next;
  bool _saving = false;
  String? _error;

  ServerContract? get _income => widget.income;

  /// Nur ein selbst eingetragener Eingang lässt sich ändern; ein erkannter folgt
  /// den Buchungen.
  bool get _editable => _income == null || _income!.manual;

  @override
  void initState() {
    super.initState();
    final income = _income;
    _name = TextEditingController(text: income?.name ?? '');
    _amount = TextEditingController(
      text: income == null
          ? ''
          : (income.amountCents / 100).toStringAsFixed(2).replaceAll('.', ','),
    );
    _pattern = TextEditingController(text: income?.matchPattern ?? '');
    _next = income?.nextDue == null
        ? null
        : DateTime.tryParse(income!.nextDue!);
  }

  @override
  void dispose() {
    _name.dispose();
    _amount.dispose();
    _pattern.dispose();
    super.dispose();
  }

  Future<void> _run(Future<String?> Function() call, String done) async {
    setState(() {
      _saving = true;
      _error = null;
    });
    final error = await call();
    if (!mounted) return;
    if (error != null) {
      setState(() {
        _saving = false;
        _error = error;
      });
      return;
    }
    final messenger = ScaffoldMessenger.maybeOf(context);
    Navigator.of(context).pop();
    messenger
      ?..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(done)));
  }

  Future<void> _save() async {
    final name = _name.text.trim();
    if (name.isEmpty) {
      setState(() => _error = 'Bitte gib an, von wem das Geld kommt.');
      return;
    }
    final cents = parseAmountToCents(_amount.text.trim());
    if (cents == null || cents <= 0) {
      setState(() => _error = 'Bitte gib den Betrag an, der ankommt.');
      return;
    }
    final fields = <String, dynamic>{
      'name': name,
      'amount_cents': cents,
      'interval': 'monatlich',
      if (_next != null) 'next_due': formatIsoDate(_next!),
      'match_pattern': _pattern.text.trim().isEmpty
          ? null
          : _pattern.text.trim(),
    };
    final income = _income;
    if (income == null) {
      await _run(
        () => widget.controller.createContract(fields),
        'Einkommen eingetragen',
      );
    } else {
      fields.remove('interval');
      await _run(
        () => widget.controller.updateContract(income.key, fields),
        'Einkommen gespeichert',
      );
    }
  }

  Future<void> _pickNext() async {
    final now = DateTime.now();
    final picked = await showDatePicker(
      context: context,
      initialDate: _next ?? DateTime(now.year, now.month + 1, 0),
      firstDate: DateTime(now.year - 1),
      lastDate: DateTime(now.year + 2),
      helpText: 'Nächster Eingang',
    );
    if (picked != null && mounted) setState(() => _next = picked);
  }

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    final income = _income;
    return SafeArea(
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              income == null ? 'Einkommen eintragen' : income.name,
              style: textTheme.titleLarge,
            ),
            const SizedBox(height: 8),
            Text(
              income == null
                  ? 'Für einen Eingang, den Kassensturz noch nicht erkannt '
                        'hat, etwa einen neuen Arbeitgeber. Mit dem Absender, '
                        'wie er in der Buchung steht, findet Kassensturz die '
                        'Eingänge selbst.'
                  : income.manual
                  ? 'Selbst eingetragen.'
                  : 'Aus deinen Buchungen erkannt. Betrag und Termin folgen '
                        'den Eingängen.',
              style: textTheme.bodySmall,
            ),
            const SizedBox(height: 14),
            if (_editable) ...[
              TextField(
                controller: _name,
                enabled: !_saving,
                maxLength: 60,
                textCapitalization: TextCapitalization.sentences,
                decoration: const InputDecoration(
                  labelText: 'Von wem, z. B. Stadt Krefeld',
                  counterText: '',
                ),
              ),
              const SizedBox(height: 12),
              TextField(
                controller: _amount,
                enabled: !_saving,
                keyboardType: const TextInputType.numberWithOptions(
                  decimal: true,
                ),
                decoration: const InputDecoration(
                  labelText: 'Betrag, der ankommt (netto)',
                  suffixText: '€',
                ),
              ),
              const SizedBox(height: 12),
              TextField(
                controller: _pattern,
                enabled: !_saving,
                maxLength: 60,
                decoration: const InputDecoration(
                  labelText: 'Absender in der Buchung (optional)',
                  counterText: '',
                ),
              ),
              const SizedBox(height: 8),
              Align(
                alignment: Alignment.centerLeft,
                child: OutlinedButton.icon(
                  onPressed: _saving ? null : _pickNext,
                  icon: const Icon(Icons.event_rounded, size: 18),
                  label: Text(
                    _next == null
                        ? 'Nächsten Eingang wählen'
                        : 'Nächster Eingang ${formatDate(_next!)}',
                  ),
                ),
              ),
            ] else
              for (final (label, value) in <(String, String)>[
                ('Betrag', formatSignedEuro(income!.amountCents / 100)),
                if (income.interval != null) ('Rhythmus', income.interval!),
                if (income.nextDue != null && _next != null)
                  ('Nächster Eingang', formatDate(_next!)),
                if (income.accountName != null) ('Konto', income.accountName!),
              ])
                Padding(
                  padding: const EdgeInsets.symmetric(vertical: 4),
                  child: Row(
                    children: [
                      Expanded(child: Text(label, style: textTheme.bodyMedium)),
                      Text(value, style: textTheme.titleSmall),
                    ],
                  ),
                ),
            if (_error != null) ...[
              const SizedBox(height: 12),
              Text(
                _error!,
                style: textTheme.bodySmall?.copyWith(color: klar.warn),
              ),
            ],
            const SizedBox(height: 18),
            if (_editable)
              FilledButton(
                onPressed: _saving ? null : _save,
                child: Text(income == null ? 'Eintragen' : 'Speichern'),
              ),
            if (income != null && !income.mainIncome) ...[
              const SizedBox(height: 8),
              OutlinedButton(
                onPressed: _saving
                    ? null
                    : () => _run(
                        () => widget.controller.updateContract(income.key, {
                          'main_income': true,
                        }),
                        '${income.name} ist jetzt das Hauptgehalt',
                      ),
                child: const Text('Als Hauptgehalt festlegen'),
              ),
            ],
            if (income != null && income.mainIncome) ...[
              const SizedBox(height: 8),
              Text(
                'Das ist dein Hauptgehalt: „Bis zum nächsten Gehalt“ rechnet '
                'bis zu diesem Eingang.',
                style: textTheme.bodySmall,
              ),
            ],
            if (income != null) ...[
              const SizedBox(height: 8),
              TextButton(
                onPressed: _saving
                    ? null
                    : () => _run(
                        () => widget.controller.deleteContract(income.key),
                        income.manual
                            ? 'Einkommen gelöscht'
                            : 'Eingang ausgeblendet',
                      ),
                style: TextButton.styleFrom(foregroundColor: klar.warn),
                child: Text(
                  income.manual ? 'Löschen' : 'Ist kein Einkommen – ausblenden',
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}
