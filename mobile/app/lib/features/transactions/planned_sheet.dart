import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/formatting.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/networking/mobile_models.dart';
import '../accounts/paypal_credit_page.dart';
import '../dashboard/plans.dart';
import '../more/vorab_page.dart';

/// Was beim Antippen eines geplanten Umsatzes passiert. Null, wenn dieses Handy
/// oder der Server ihn nicht ändern kann.
VoidCallback? plannedAction(
  BuildContext context, {
  required MobileConnectionController controller,
  required Map<String, dynamic> item,
}) {
  final ref = item['ref'];
  if (ref is! Map) return null;
  void open(Widget page) =>
      Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => page));
  void sheet(Widget child) => showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
    builder: (context) => Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
      child: child,
    ),
  );
  switch (ref['kind']) {
    case 'contract' when controller.canEditUpcoming:
      return () => sheet(PlannedPaymentSheet(controller, item));
    case 'transfer' when controller.canManageTransfers:
      return () => sheet(PlannedTransferSheet(controller, item));
    case 'planned' when controller.canManagePlans:
      final plans = controller.overviewData?['plans'];
      final open = plans is Map ? plans['planned'] : null;
      final plan = open is List
          ? open.whereType<Map>().where((p) => p['id'] == ref['id']).firstOrNull
          : null;
      if (plan == null) return null;
      return () => showPlanActions(
        context,
        controller: controller,
        item: Map<String, dynamic>.from(plan),
        expense: true,
      );
    case 'paypal' when controller.canShowPaypalCredit:
      return () => open(PaypalCreditPage(controller: controller));
    case 'tax' when controller.canShowVorab:
      return () => open(VorabPage(controller: controller));
  }
  return null;
}

String _amountText(int cents) =>
    (cents.abs() / 100).toStringAsFixed(2).replaceAll('.', ',');

/// Eine erwartete Zahlung aus einem Vertrag: Betrag und Tag gelten nur für sie,
/// Kategorie und Konto dauerhaft.
class PlannedPaymentSheet extends StatefulWidget {
  const PlannedPaymentSheet(this.controller, this.item, {super.key});

  final MobileConnectionController controller;
  final Map<String, dynamic> item;

  @override
  State<PlannedPaymentSheet> createState() => _PlannedPaymentSheetState();
}

class _PlannedPaymentSheetState extends State<PlannedPaymentSheet> {
  late final Map<String, dynamic> _ref = Map<String, dynamic>.from(
    widget.item['ref'] as Map,
  );
  late final int _cents = widget.item['amount_cents'] as int;
  late final _amount = TextEditingController(text: _amountText(_cents));
  late final DateTime _expected =
      DateTime.tryParse(widget.item['booking_date']?.toString() ?? '') ??
      DateTime.now();
  late DateTime _day = _expected;
  late final int? _oldCategory = widget.item['category'] is Map
      ? (widget.item['category'] as Map)['id'] as int?
      : null;
  late final int? _oldAccount = widget.item['account_id'] as int?;
  late int? _category = _oldCategory;
  late int? _account = _oldAccount;
  bool _saving = false;
  String? _error;

  @override
  void dispose() {
    _amount.dispose();
    super.dispose();
  }

  /// Nur Konten, die in der Prognose zählen: Auf einem anderen verschwände die
  /// Zahlung aus der Liste.
  Map<int, String> get _accounts {
    final raw = widget.controller.overviewData?['accounts'];
    return {
      if (_oldAccount != null)
        _oldAccount: widget.item['account_name']?.toString() ?? 'Konto',
      if (raw is List)
        for (final a in raw.whereType<Map>())
          if (a['id'] is int && a['in_forecast'] == true)
            a['id'] as int: a['name']?.toString() ?? 'Konto',
    };
  }

  Map<int, String> get _categories {
    final kind = _cents > 0 ? 'income' : 'expense';
    final current = widget.item['category'];
    return {
      if (_oldCategory != null && current is Map)
        _oldCategory: current['name']?.toString() ?? 'Kategorie',
      for (final c in widget.controller.categories)
        if (c.kind == kind) c.id: c.name,
    };
  }

  Future<void> _pickDay() async {
    final today = DateUtils.dateOnly(DateTime.now());
    final first = DateUtils.addDaysToDate(today, 1);
    final picked = await showDatePicker(
      context: context,
      initialDate: _day.isBefore(first) ? first : _day,
      firstDate: first,
      lastDate: DateUtils.addDaysToDate(today, 365),
    );
    if (picked != null && mounted) setState(() => _day = picked);
  }

  Future<void> _run(
    Future<String?> Function() call,
    String done, {
    SnackBarAction? action,
  }) async {
    setState(() {
      _saving = true;
      _error = null;
    });
    final messenger = ScaffoldMessenger.of(context);
    final error = await call();
    if (!mounted) return;
    if (error != null) {
      setState(() {
        _saving = false;
        _error = error;
      });
      return;
    }
    Navigator.of(context).pop();
    messenger.showSnackBar(
      SnackBar(content: Text(done), action: action, persist: false),
    );
  }

  Future<String?> _change(Map<String, dynamic> fields) async =>
      (await widget.controller.request(
        'POST',
        '/api/v1/upcoming/change',
        body: {'key': _ref['key'], 'due': _ref['due'], ...fields},
        reload: true,
      )).error;

  Future<void> _save() async {
    final cents = parseAmountToCents(_amount.text.trim());
    if (cents == null) {
      setState(() => _error = 'Bitte einen Betrag größer als 0 eingeben.');
      return;
    }
    final fields = <String, dynamic>{
      if (cents != _cents.abs()) 'amount_cents': _cents < 0 ? -cents : cents,
      if (!DateUtils.isSameDay(_day, _expected)) 'date': formatIsoDate(_day),
      if (_category != _oldCategory) 'category_id': _category,
      if (_account != _oldAccount) 'account_id': _account,
    };
    if (fields.isEmpty) {
      Navigator.of(context).pop();
      return;
    }
    await _run(() => _change(fields), 'Gespeichert');
  }

  Future<void> _skip() async {
    final messenger = ScaffoldMessenger.of(context);
    await _run(
      () => _change({'skip': true}),
      'Fällt diesmal aus',
      action: SnackBarAction(
        label: 'Rückgängig',
        onPressed: () async {
          final error = await _change({'skip': false});
          if (error != null && messenger.mounted) {
            messenger.showSnackBar(SnackBar(content: Text(error)));
          }
        },
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    return _SheetBody(
      title: widget.item['counterparty']?.toString() ?? 'Geplante Zahlung',
      error: _error,
      children: [
        TextField(
          controller: _amount,
          enabled: !_saving,
          keyboardType: const TextInputType.numberWithOptions(decimal: true),
          decoration: const InputDecoration(
            labelText: 'Betrag',
            suffixText: '€',
          ),
        ),
        const SizedBox(height: 12),
        OutlinedButton.icon(
          onPressed: _saving ? null : _pickDay,
          icon: const Icon(Icons.event_rounded, size: 18),
          label: Text('Am ${formatDate(_day)}'),
        ),
        const SizedBox(height: 12),
        _Choice(
          label: 'Kategorie',
          value: _category,
          options: _categories,
          onChanged: _saving ? null : (id) => setState(() => _category = id),
        ),
        const SizedBox(height: 12),
        _Choice(
          label: 'Konto',
          value: _account,
          options: _accounts,
          onChanged: _saving ? null : (id) => setState(() => _account = id),
        ),
        const SizedBox(height: 10),
        Text(
          'Betrag und Datum gelten nur für diese Zahlung, Kategorie und Konto '
          'dauerhaft.',
          style: textTheme.bodySmall,
        ),
        const SizedBox(height: 16),
        FilledButton(
          onPressed: _saving ? null : _save,
          child: const Text('Speichern'),
        ),
        const SizedBox(height: 8),
        TextButton(
          onPressed: _saving ? null : _skip,
          child: const Text('Fällt diesmal aus'),
        ),
        if (widget.controller.canEditContracts)
          TextButton(
            onPressed: _saving
                ? null
                : () => _run(
                    () => widget.controller.updateContract(
                      _ref['key'].toString(),
                      {'status': 'ignored'},
                    ),
                    'Zählt nicht mehr. Unter „Ausgeblendete Zahlungen“ bei '
                    'den Verträgen holst du sie zurück.',
                  ),
            style: TextButton.styleFrom(
              foregroundColor: KlarColors.of(context).warn,
            ),
            child: const Text('Kommt nicht mehr'),
          ),
        if (_ref['changed'] == true)
          TextButton(
            onPressed: _saving
                ? null
                : () => _run(() => _change({'reset': true}), 'Zurückgesetzt'),
            child: const Text('Änderungen zurücksetzen'),
          ),
      ],
    );
  }
}

/// Eine regelmäßige Umbuchung. Betrag und Tag gelten ab jetzt immer; aus einer
/// erkannten wird dabei eine eigene.
class PlannedTransferSheet extends StatefulWidget {
  const PlannedTransferSheet(this.controller, this.item, {super.key});

  final MobileConnectionController controller;
  final Map<String, dynamic> item;

  @override
  State<PlannedTransferSheet> createState() => _PlannedTransferSheetState();
}

class _PlannedTransferSheetState extends State<PlannedTransferSheet> {
  late final Map<String, dynamic> _ref = Map<String, dynamic>.from(
    widget.item['ref'] as Map,
  );
  late final _amount = TextEditingController(
    text: _amountText(widget.item['amount_cents'] as int),
  );
  late final _day = TextEditingController(text: '${_ref['day'] ?? 1}');
  bool _saving = false;
  String? _error;

  int? get _rule => _ref['rule_id'] is int ? _ref['rule_id'] as int : null;
  String? get _detected => _ref['detected_key'] as String?;

  @override
  void dispose() {
    _amount.dispose();
    _day.dispose();
    super.dispose();
  }

  Future<void> _run(Future<String?> Function() call, String done) async {
    setState(() {
      _saving = true;
      _error = null;
    });
    final messenger = ScaffoldMessenger.of(context);
    final error = await call();
    if (!mounted) return;
    if (error != null) {
      setState(() {
        _saving = false;
        _error = error;
      });
      return;
    }
    Navigator.of(context).pop();
    messenger.showSnackBar(SnackBar(content: Text(done)));
  }

  Future<void> _save() async {
    final cents = parseAmountToCents(_amount.text.trim());
    final day = int.tryParse(_day.text.trim());
    if (cents == null) {
      setState(() => _error = 'Bitte einen Betrag größer als 0 eingeben.');
      return;
    }
    if (day == null || day < 1 || day > 31) {
      setState(() => _error = 'Der Tag muss zwischen 1 und 31 liegen.');
      return;
    }
    final rule = _rule;
    await _run(
      () => widget.controller.changeTransfer(
        (api) => rule != null
            ? api.call(
                'PATCH',
                '/api/v1/transfers/$rule',
                body: {'cents': cents, 'day': day},
              )
            : api.createTransfer({
                'source_id': _ref['source_id'],
                'target_id': _ref['target_id'],
                'cents': cents,
                'day': day,
                'detected_key': _detected,
              }),
      ),
      'Gespeichert',
    );
  }

  /// Ohne die eigene Regel käme eine erkannte Umbuchung sonst gleich wieder.
  Future<String?> _remove() => widget.controller.changeTransfer((api) async {
    final rule = _rule;
    final detected = _detected;
    if (detected != null) await api.excludeTransfer(detected);
    return rule != null ? api.deleteTransfer(rule) : <String, dynamic>{};
  });

  @override
  Widget build(BuildContext context) => _SheetBody(
    title: widget.item['counterparty']?.toString() ?? 'Umbuchung',
    error: _error,
    children: [
      TextField(
        controller: _amount,
        enabled: !_saving,
        keyboardType: const TextInputType.numberWithOptions(decimal: true),
        decoration: const InputDecoration(labelText: 'Betrag', suffixText: '€'),
      ),
      const SizedBox(height: 12),
      TextField(
        controller: _day,
        enabled: !_saving,
        keyboardType: TextInputType.number,
        decoration: const InputDecoration(labelText: 'Am Tag'),
      ),
      const SizedBox(height: 10),
      Text(
        'Gilt für diese und alle folgenden Umbuchungen.',
        style: Theme.of(context).textTheme.bodySmall,
      ),
      const SizedBox(height: 16),
      FilledButton(
        onPressed: _saving ? null : _save,
        child: const Text('Speichern'),
      ),
      const SizedBox(height: 8),
      TextButton(
        onPressed: _saving ? null : () => _run(_remove, 'Zählt nicht mehr'),
        style: TextButton.styleFrom(
          foregroundColor: KlarColors.of(context).warn,
        ),
        child: const Text('Kommt nicht mehr'),
      ),
    ],
  );
}

class _SheetBody extends StatelessWidget {
  const _SheetBody({required this.title, required this.children, this.error});

  final String title;
  final String? error;
  final List<Widget> children;

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    return SafeArea(
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 12),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(title, style: textTheme.titleLarge),
            const SizedBox(height: 14),
            ...children,
            if (error != null) ...[
              const SizedBox(height: 8),
              Text(
                error!,
                style: textTheme.bodySmall?.copyWith(
                  color: KlarColors.of(context).warn,
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _Choice extends StatelessWidget {
  const _Choice({
    required this.label,
    required this.value,
    required this.options,
    required this.onChanged,
  });

  final String label;
  final int? value;
  final Map<int, String> options;
  final ValueChanged<int?>? onChanged;

  @override
  Widget build(BuildContext context) => DropdownButtonFormField<int>(
    initialValue: value,
    isExpanded: true,
    menuMaxHeight: 420,
    decoration: InputDecoration(labelText: label),
    items: [
      for (final option in options.entries)
        DropdownMenuItem(
          value: option.key,
          child: Text(option.value, overflow: TextOverflow.ellipsis),
        ),
    ],
    onChanged: onChanged,
  );
}
