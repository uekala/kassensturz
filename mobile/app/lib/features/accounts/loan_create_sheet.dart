import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/networking/mobile_models.dart';
import '../../core/widgets/klar_widgets.dart';

/// Öffnet das Formular für einen neuen Kredit. Gibt true zurück, wenn er angelegt ist.
Future<bool?> showLoanCreateSheet(
  BuildContext context, {
  required MobileConnectionController controller,
}) => showModalBottomSheet<bool>(
  context: context,
  isScrollControlled: true,
  showDragHandle: true,
  builder: (context) => Padding(
    padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
    child: LoanCreateSheet(controller: controller),
  ),
);

/// Prozent mit bis zu drei Nachkommastellen als Tausendstel; null bei Unsinn.
int? parseRateMilli(String text) {
  final value = double.tryParse(text.trim().replaceAll(',', '.'));
  if (value == null || value < 0 || value > 30) return null;
  return (value * 1000).round();
}

/// Name, heutige Restschuld, Sollzins und Monatsrate in einem Schritt.
class LoanCreateSheet extends StatefulWidget {
  const LoanCreateSheet({required this.controller, super.key});

  final MobileConnectionController controller;

  @override
  State<LoanCreateSheet> createState() => _LoanCreateSheetState();
}

class _LoanCreateSheetState extends State<LoanCreateSheet> {
  final _name = TextEditingController();
  final _rest = TextEditingController();
  final _rate = TextEditingController();
  final _payment = TextEditingController();
  final _balloon = TextEditingController();
  bool _isBalloon = false;
  DateTime? _end;
  bool _saving = false;
  String? _error;

  @override
  void dispose() {
    _name.dispose();
    _rest.dispose();
    _rate.dispose();
    _payment.dispose();
    _balloon.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    final name = _name.text.trim();
    if (name.isEmpty) {
      setState(() => _error = 'Bitte gib dem Kredit einen Namen.');
      return;
    }
    final rest = parseAmountToCents(_rest.text.trim());
    if (rest == null) {
      setState(
        () => _error = 'Bitte gib die heutige Restschuld als Betrag ein.',
      );
      return;
    }
    int? rate;
    if (_rate.text.trim().isNotEmpty) {
      rate = parseRateMilli(_rate.text);
      if (rate == null) {
        setState(() => _error = 'Der Sollzins muss zwischen 0 und 30 liegen.');
        return;
      }
    }
    int? payment;
    if (_payment.text.trim().isNotEmpty) {
      payment = parseAmountToCents(_payment.text.trim());
      if (payment == null) {
        setState(() => _error = 'Bitte gib die Monatsrate als Betrag ein.');
        return;
      }
    }
    int? balloon;
    if (_isBalloon) {
      balloon = parseAmountToCents(_balloon.text.trim());
      if (balloon == null) {
        setState(() => _error = 'Bitte gib die Schlussrate als Betrag ein.');
        return;
      }
      if (_end == null) {
        setState(() => _error = 'Bitte wähle das Laufzeitende.');
        return;
      }
    }
    setState(() {
      _saving = true;
      _error = null;
    });
    final navigator = Navigator.of(context);
    final messenger = ScaffoldMessenger.maybeOf(context);
    final error = await widget.controller.createLoan(
      name: name,
      restCents: rest,
      rateMilli: rate,
      paymentCents: payment,
      balloonCents: balloon,
      maturesOn: _isBalloon && _end != null ? formatIsoDate(_end!) : null,
    );
    if (!mounted) return;
    if (error != null) {
      setState(() {
        _saving = false;
        _error = error;
      });
      return;
    }
    navigator.pop(true);
    messenger
      ?..hideCurrentSnackBar()
      ..showSnackBar(const SnackBar(content: Text('Kredit angelegt.')));
  }

  Future<void> _pickEnd() async {
    final now = DateTime.now();
    final picked = await showDatePicker(
      context: context,
      initialDate: _end ?? DateTime(now.year + 3, now.month, now.day),
      firstDate: now,
      lastDate: DateTime(now.year + 40),
      helpText: 'Laufzeitende',
    );
    if (picked != null && mounted) setState(() => _end = picked);
  }

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final klar = KlarColors.of(context);
    const amount = TextInputType.numberWithOptions(decimal: true);
    return SafeArea(
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text('Kredit anlegen', style: textTheme.titleLarge),
            const SizedBox(height: 6),
            Text(
              'Die Zahlen stehen im Kreditvertrag oder im letzten Auszug der '
              'Bank. Mit Zins und Rate rechnet Kassensturz Restlaufzeit und '
              'Restschuld jeden Monat weiter.',
              style: textTheme.bodySmall,
            ),
            const SizedBox(height: 14),
            TextField(
              controller: _name,
              enabled: !_saving,
              autofocus: true,
              maxLength: 60,
              textCapitalization: TextCapitalization.sentences,
              decoration: const InputDecoration(
                labelText: 'Name, z. B. Autokredit',
                counterText: '',
              ),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: _rest,
              enabled: !_saving,
              keyboardType: amount,
              decoration: const InputDecoration(
                labelText: 'Restschuld heute',
                suffixText: '€',
              ),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: _rate,
              enabled: !_saving,
              keyboardType: amount,
              decoration: const InputDecoration(
                labelText: 'Sollzins pro Jahr',
                suffixText: '%',
              ),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: _payment,
              enabled: !_saving,
              keyboardType: amount,
              decoration: const InputDecoration(
                labelText: 'Monatsrate',
                suffixText: '€',
              ),
            ),
            const SizedBox(height: 8),
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              value: _isBalloon,
              onChanged: _saving
                  ? null
                  : (value) => setState(() => _isBalloon = value),
              title: const Text('Ballonkredit'),
              subtitle: const Text('Am Ende bleibt eine Schlussrate offen.'),
            ),
            if (_isBalloon) ...[
              TextField(
                controller: _balloon,
                enabled: !_saving,
                keyboardType: amount,
                decoration: const InputDecoration(
                  labelText: 'Schlussrate laut Vertrag',
                  suffixText: '€',
                ),
              ),
              const SizedBox(height: 8),
              Align(
                alignment: Alignment.centerLeft,
                child: OutlinedButton.icon(
                  onPressed: _saving ? null : _pickEnd,
                  icon: const Icon(Icons.event_rounded, size: 18),
                  label: Text(
                    _end == null
                        ? 'Laufzeitende wählen'
                        : 'Laufzeitende ${formatShortDate(formatIsoDate(_end!))}',
                  ),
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
                child: Text(_saving ? 'Einen Moment …' : 'Kredit anlegen'),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
