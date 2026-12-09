import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/formatting.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/networking/mobile_models.dart';
import '../../core/widgets/klar_widgets.dart';

/// Was sich in der App anlegen lässt; Taschengeld bleibt in der Weboberfläche.
const accountKindLabels = <String, String>{
  'giro': 'Girokonto',
  'tagesgeld': 'Tagesgeld',
  'sparkonto': 'Sparkonto',
  'kreditkarte': 'Kreditkarte',
  'paypal': 'PayPal',
  'bargeld': 'Bargeld',
  'depot': 'Depot',
  'festgeld': 'Festgeld',
  'vl': 'VL / Bausparen',
  'immobilie': 'Immobilie',
  'fahrzeug': 'Fahrzeug',
  'kredit': 'Kredit',
  'sonstiges': 'Sonstiges',
};

/// Legt ein Konto an ([accountId] ist null) oder ändert eines.
Future<void> showAccountEditSheet(
  BuildContext context, {
  required MobileConnectionController controller,
  int? accountId,
  String name = '',
  bool loan = false,
  bool vehicle = false,
  int? depreciationMilli,
}) => showModalBottomSheet<void>(
  context: context,
  isScrollControlled: true,
  showDragHandle: true,
  builder: (context) => Padding(
    padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
    child: AccountEditSheet(
      controller: controller,
      accountId: accountId,
      name: name,
      loan: loan,
      vehicle: vehicle,
      depreciationMilli: depreciationMilli,
    ),
  ),
);

class AccountEditSheet extends StatefulWidget {
  const AccountEditSheet({
    required this.controller,
    this.accountId,
    this.name = '',
    this.loan = false,
    this.vehicle = false,
    this.depreciationMilli,
    super.key,
  });

  final MobileConnectionController controller;

  /// Null legt ein neues Konto an.
  final int? accountId;
  final String name;

  /// Ein Kredit hat zusätzlich Sollzins und Monatsrate.
  final bool loan;

  /// Ein Fahrzeug hat einen Wertverlust pro Jahr ([depreciationMilli]).
  final bool vehicle;
  final int? depreciationMilli;

  @override
  State<AccountEditSheet> createState() => _AccountEditSheetState();
}

class _AccountEditSheetState extends State<AccountEditSheet> {
  late final TextEditingController _name;
  final _rate = TextEditingController();
  final _payment = TextEditingController();
  final _balloon = TextEditingController();
  final _value = TextEditingController();
  final _amount = TextEditingController();
  final _down = TextEditingController();
  DateTime? _start;
  late final TextEditingController _loss;
  DateTime? _end;
  String _kind = 'giro';
  bool _saving = false;
  String? _error;

  bool get _isNew => widget.accountId == null;

  @override
  void initState() {
    super.initState();
    _name = TextEditingController(text: widget.name);
    final loss = widget.depreciationMilli;
    _loss = TextEditingController(
      text: loss == null ? '' : formatPercentMilli(loss),
    );
  }

  @override
  void dispose() {
    _name.dispose();
    _rate.dispose();
    _payment.dispose();
    _balloon.dispose();
    _value.dispose();
    _amount.dispose();
    _down.dispose();
    _loss.dispose();
    super.dispose();
  }

  /// Wertverlust in Prozent als Tausendstel; null bei Unsinn. 0 heißt keiner.
  static int? _lossMilli(String text) {
    final value = double.tryParse(
      text.trim().replaceAll('%', '').trim().replaceAll(',', '.'),
    );
    if (value == null || value < 0 || value > 50) return null;
    return (value * 1000).round();
  }

  static const _valueKinds = {
    'depot',
    'festgeld',
    'vl',
    'immobilie',
    'fahrzeug',
  };

  /// Prozent mit bis zu drei Nachkommastellen als Tausendstel; null bei Unsinn.
  static int? _rateMilli(String text) {
    final value = double.tryParse(text.trim().replaceAll(',', '.'));
    if (value == null || value < 0 || value > 30) return null;
    return (value * 1000).round();
  }

  Future<void> _finish(Future<String?> call, String done) async {
    setState(() {
      _saving = true;
      _error = null;
    });
    final navigator = Navigator.of(context);
    final messenger = ScaffoldMessenger.maybeOf(context);
    final error = await call;
    if (!mounted) return;
    if (error != null) {
      setState(() {
        _saving = false;
        _error = error;
      });
      return;
    }
    navigator.pop();
    messenger
      ?..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(done)));
  }

  Future<void> _save() async {
    final name = _name.text.trim();
    if (name.isEmpty) {
      setState(() => _error = 'Bitte gib dem Konto einen Namen.');
      return;
    }
    final id = widget.accountId;
    if (id == null) {
      int? value;
      int? loss;
      if (_valueKinds.contains(_kind) && _value.text.trim().isNotEmpty) {
        value = parseAmountToCents(_value.text.trim());
        if (value == null) {
          setState(() => _error = 'Bitte gib den Wert als Betrag ein.');
          return;
        }
      }
      if (_kind == 'fahrzeug' && _loss.text.trim().isNotEmpty) {
        loss = _lossMilli(_loss.text);
        if (loss == null) {
          setState(
            () => _error = 'Der Wertverlust muss zwischen 0 und 50 liegen.',
          );
          return;
        }
      }
      await _finish(
        value == null && loss == null
            ? widget.controller.createAccount(name, _kind)
            : widget.controller.createAccountWithValue(
                name,
                _kind,
                valueCents: value,
                depreciationMilli: loss,
              ),
        'Konto angelegt.',
      );
      return;
    }
    if (widget.vehicle) {
      final text = _loss.text.trim();
      final before = widget.depreciationMilli;
      final loss = text.isEmpty ? 0 : _lossMilli(text);
      if (loss == null) {
        setState(
          () => _error = 'Der Wertverlust muss zwischen 0 und 50 liegen.',
        );
        return;
      }
      if (loss != (before ?? 0)) {
        final error = await widget.controller.updateAccount(id, {
          'depreciation_milli': loss == 0 ? null : loss,
          if (name != widget.name) 'name': name,
        });
        if (!mounted) return;
        if (error != null) {
          setState(() => _error = error);
          return;
        }
        Navigator.of(context).pop();
        ScaffoldMessenger.maybeOf(
          context,
        )?.showSnackBar(const SnackBar(content: Text('Gespeichert.')));
        return;
      }
    }
    final changes = <String, dynamic>{};
    if (name != widget.name) changes['name'] = name;
    if (widget.loan && _rate.text.trim().isNotEmpty) {
      final milli = _rateMilli(_rate.text);
      if (milli == null) {
        setState(() => _error = 'Der Sollzins muss zwischen 0 und 30 liegen.');
        return;
      }
      changes['loan_rate_milli'] = milli;
    }
    if (widget.loan && _payment.text.trim().isNotEmpty) {
      final cents = parseAmountToCents(_payment.text.trim());
      if (cents == null) {
        setState(() => _error = 'Bitte gib die Monatsrate als Betrag ein.');
        return;
      }
      changes['loan_payment_cents'] = cents;
    }
    if (widget.loan && _balloon.text.trim().isNotEmpty) {
      final text = _balloon.text.trim();
      final cents = text == '0' ? 0 : parseAmountToCents(text);
      if (cents == null) {
        setState(() => _error = 'Bitte gib die Schlussrate als Betrag ein.');
        return;
      }
      changes['loan_balloon_cents'] = cents == 0 ? null : cents;
    }
    if (widget.loan && _end != null) {
      changes['matures_on'] = formatIsoDate(_end!);
    }
    for (final (field, key, word) in [
      (_amount, 'loan_amount_cents', 'den Kreditbetrag'),
      (_down, 'loan_down_cents', 'die Anzahlung'),
    ]) {
      final text = field.text.trim();
      if (!widget.loan || text.isEmpty) continue;
      final cents = text == '0' ? 0 : parseAmountToCents(text);
      if (cents == null) {
        setState(() => _error = 'Bitte gib $word als Betrag ein.');
        return;
      }
      changes[key] = cents == 0 ? null : cents;
    }
    if (widget.loan && _start != null) {
      changes['loan_start'] = formatIsoDate(_start!);
    }
    if (changes.isEmpty) {
      Navigator.of(context).pop();
      return;
    }
    await _finish(widget.controller.updateAccount(id, changes), 'Gespeichert.');
  }

  Widget _lossField() => TextField(
    controller: _loss,
    enabled: !_saving,
    keyboardType: const TextInputType.numberWithOptions(decimal: true),
    decoration: const InputDecoration(
      labelText: 'Wertverlust pro Jahr',
      helperText: 'Der Wert sinkt jeden Monat ein Stück, z. B. 15 % im Jahr.',
      suffixText: '%',
    ),
  );

  Future<void> _pickStart() async {
    final now = DateTime.now();
    final picked = await showDatePicker(
      context: context,
      initialDate: _start ?? DateTime(now.year - 1, now.month, 1),
      firstDate: DateTime(now.year - 40),
      lastDate: now,
      helpText: 'Kreditbeginn',
    );
    if (picked != null && mounted) setState(() => _start = picked);
  }

  Future<void> _pickEnd() async {
    final now = DateTime.now();
    final picked = await showDatePicker(
      context: context,
      initialDate: _end ?? DateTime(now.year + 3, now.month, now.day),
      firstDate: DateTime(now.year - 1),
      lastDate: DateTime(now.year + 40),
      helpText: 'Laufzeitende',
    );
    if (picked != null && mounted) setState(() => _end = picked);
  }

  Future<void> _hide() async {
    final id = widget.accountId;
    if (id == null) return;
    final sure = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('Konto ausblenden?'),
        content: Text(
          '„${widget.name}“ verschwindet aus der App und zählt nicht mehr '
          'mit. Die Buchungen bleiben erhalten; einblenden lässt es sich in '
          'der Weboberfläche von Kassensturz.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(dialogContext).pop(false),
            child: const Text('Abbrechen'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(dialogContext).pop(true),
            child: const Text('Ausblenden'),
          ),
        ],
      ),
    );
    if (sure != true || !mounted) return;
    await _finish(
      widget.controller.updateAccount(id, {'archived': true}),
      'Konto ausgeblendet.',
    );
  }

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final klar = KlarColors.of(context);
    return SafeArea(
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(
              _isNew ? 'Konto anlegen' : 'Konto bearbeiten',
              style: textTheme.titleLarge,
            ),
            const SizedBox(height: 14),
            TextField(
              controller: _name,
              enabled: !_saving,
              autofocus: _isNew,
              maxLength: 60,
              textCapitalization: TextCapitalization.sentences,
              decoration: const InputDecoration(
                labelText: 'Name',
                counterText: '',
              ),
            ),
            if (_isNew) ...[
              const SizedBox(height: 12),
              DropdownButtonFormField<String>(
                initialValue: _kind,
                decoration: const InputDecoration(labelText: 'Art'),
                items: [
                  for (final entry in accountKindLabels.entries)
                    DropdownMenuItem(
                      value: entry.key,
                      child: Text(entry.value),
                    ),
                ],
                onChanged: _saving
                    ? null
                    : (value) => setState(() => _kind = value ?? _kind),
              ),
              if (_valueKinds.contains(_kind)) ...[
                const SizedBox(height: 12),
                TextField(
                  controller: _value,
                  enabled: !_saving,
                  keyboardType: const TextInputType.numberWithOptions(
                    decimal: true,
                  ),
                  decoration: const InputDecoration(
                    labelText: 'Wert heute (optional)',
                    suffixText: '€',
                  ),
                ),
              ],
              if (_kind == 'fahrzeug') ...[
                const SizedBox(height: 12),
                _lossField(),
              ],
              const SizedBox(height: 8),
              Text(
                _valueKinds.contains(_kind)
                    ? 'Den Wert trägst du von Hand ein; er zählt zum Vermögen, '
                          'nicht zum Kontostand.'
                    : 'Das Konto hat keinen Bankabruf. Umsätze trägst du von '
                          'Hand ein oder importierst sie aus einem Kontoauszug.',
                style: textTheme.bodySmall,
              ),
            ],
            if (!_isNew && widget.vehicle) ...[
              const SizedBox(height: 12),
              _lossField(),
            ],
            if (!_isNew && widget.loan) ...[
              const SizedBox(height: 12),
              TextField(
                controller: _rate,
                enabled: !_saving,
                keyboardType: const TextInputType.numberWithOptions(
                  decimal: true,
                ),
                decoration: const InputDecoration(
                  labelText: 'Sollzins pro Jahr (leer: unverändert)',
                  suffixText: '%',
                ),
              ),
              const SizedBox(height: 12),
              TextField(
                controller: _payment,
                enabled: !_saving,
                keyboardType: const TextInputType.numberWithOptions(
                  decimal: true,
                ),
                decoration: const InputDecoration(
                  labelText: 'Monatsrate (leer: unverändert)',
                  suffixText: '€',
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
                  labelText: 'Kreditbetrag (leer: unverändert)',
                  suffixText: '€',
                ),
              ),
              const SizedBox(height: 12),
              TextField(
                controller: _down,
                enabled: !_saving,
                keyboardType: const TextInputType.numberWithOptions(
                  decimal: true,
                ),
                decoration: const InputDecoration(
                  labelText: 'Anzahlung (leer: unverändert)',
                  suffixText: '€',
                ),
              ),
              const SizedBox(height: 8),
              OutlinedButton.icon(
                onPressed: _saving ? null : _pickStart,
                icon: const Icon(Icons.event_rounded, size: 18),
                label: Text(
                  _start == null
                      ? 'Kreditbeginn ändern'
                      : 'Kreditbeginn ${formatShortDate(formatIsoDate(_start!))}',
                ),
              ),
              const SizedBox(height: 12),
              TextField(
                controller: _balloon,
                enabled: !_saving,
                keyboardType: const TextInputType.numberWithOptions(
                  decimal: true,
                ),
                decoration: const InputDecoration(
                  labelText: 'Schlussrate bei Ballonkredit (0: keine)',
                  suffixText: '€',
                ),
              ),
              const SizedBox(height: 8),
              OutlinedButton.icon(
                onPressed: _saving ? null : _pickEnd,
                icon: const Icon(Icons.event_rounded, size: 18),
                label: Text(
                  _end == null
                      ? 'Laufzeitende ändern'
                      : 'Laufzeitende ${formatShortDate(formatIsoDate(_end!))}',
                ),
              ),
            ],
            if (_error != null) ...[
              const SizedBox(height: 10),
              Text(_error!, style: TextStyle(color: klar.warn, fontSize: 13)),
            ],
            const SizedBox(height: 16),
            SizedBox(
              width: double.infinity,
              child: FilledButton(
                onPressed: _saving ? null : _save,
                child: Text(_saving ? 'Einen Moment …' : 'Speichern'),
              ),
            ),
            if (!_isNew)
              Center(
                child: TextButton(
                  onPressed: _saving ? null : _hide,
                  child: const Text('Konto ausblenden'),
                ),
              ),
          ],
        ),
      ),
    );
  }
}
