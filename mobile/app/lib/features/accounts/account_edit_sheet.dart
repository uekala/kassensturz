import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/formatting.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/networking/mobile_models.dart';
import '../../core/widgets/klar_widgets.dart';
import 'account_appearance_editor.dart';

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
  String? assetKind,
  String? assetDetails,
  int? loanAssetId,
  bool overdraft = false,
  int? overdraftCents,
  int? overdraftRateMilli,
  bool forecastWarn = true,
  int? everydayOverrideCents,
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
      assetKind: assetKind,
      assetDetails: assetDetails,
      loanAssetId: loanAssetId,
      overdraft: overdraft,
      overdraftCents: overdraftCents,
      overdraftRateMilli: overdraftRateMilli,
      forecastWarn: forecastWarn,
      everydayOverrideCents: everydayOverrideCents,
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
    this.assetKind,
    this.assetDetails,
    this.loanAssetId,
    this.overdraft = false,
    this.overdraftCents,
    this.overdraftRateMilli,
    this.forecastWarn = true,
    this.everydayOverrideCents,
    super.key,
  });

  final MobileConnectionController controller;

  /// Null legt ein neues Konto an.
  final int? accountId;
  final String name;

  /// Ein Kredit hat zusätzlich Sollzins und Monatsrate.
  final bool loan;

  /// Ein Sachwert (Fahrzeug, Immobilie: [assetKind]) hat eine Wertentwicklung
  /// pro Jahr ([depreciationMilli]) und eine Beschreibung für die Schätzung.
  final bool vehicle;
  final int? depreciationMilli;
  final String? assetKind;
  final String? assetDetails;

  /// Bei einem Kredit: der Sachwert dahinter.
  final int? loanAssetId;

  /// Ein Girokonto hat einen Dispo-Rahmen und einen Dispozins.
  final bool overdraft;
  final int? overdraftCents;
  final int? overdraftRateMilli;

  /// Ob Kassensturz warnt, wenn das Konto nach der Prognose ins Minus rutscht.
  final bool forecastWarn;

  /// Ausgaben je Monat von Hand statt aus den Buchungen; null heißt automatisch.
  final int? everydayOverrideCents;

  @override
  State<AccountEditSheet> createState() => _AccountEditSheetState();
}

class _AccountEditSheetState extends State<AccountEditSheet> {
  final _appearance = GlobalKey<AccountAppearanceEditorState>();
  late final TextEditingController _name;
  final _rate = TextEditingController();
  final _payment = TextEditingController();
  final _balloon = TextEditingController();
  final _value = TextEditingController();
  final _amount = TextEditingController();
  final _down = TextEditingController();
  DateTime? _start;
  late final TextEditingController _loss;
  late final TextEditingController _details;
  late final TextEditingController _odLimit;
  late final TextEditingController _odRate;
  late bool _warn = widget.forecastWarn;
  late final _every = TextEditingController(
    text: switch (widget.everydayOverrideCents) {
      null => '',
      0 => '0',
      final int cents => (cents / 100).toStringAsFixed(2).replaceAll('.', ','),
    },
  );
  int? _assetId;
  DateTime? _end;
  String _kind = 'giro';
  bool _saving = false;
  String? _error;

  bool get _isNew => widget.accountId == null;

  @override
  void initState() {
    super.initState();
    _name = TextEditingController(text: widget.name);
    _details = TextEditingController(text: widget.assetDetails ?? '');
    _assetId = widget.loanAssetId;
    final limit = widget.overdraftCents;
    _odLimit = TextEditingController(
      text: limit == null
          ? ''
          : (limit / 100).toStringAsFixed(2).replaceAll('.', ','),
    );
    final odRate = widget.overdraftRateMilli;
    _odRate = TextEditingController(
      text: odRate == null ? '' : formatPercentMilli(odRate),
    );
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
    _details.dispose();
    _odLimit.dispose();
    _odRate.dispose();
    _every.dispose();
    super.dispose();
  }

  /// Wertverlust in Prozent als Tausendstel; null bei Unsinn. 0 heißt keiner.
  /// Bei einer Immobilie ist ein negativer Wert eine Wertsteigerung.
  static int? _lossMilli(String text, String kind) {
    final value = double.tryParse(
      text
          .trim()
          .replaceAll('%', '')
          .replaceAll('−', '-')
          .trim()
          .replaceAll(',', '.'),
    );
    final low = kind == 'immobilie' ? -20 : 0;
    if (value == null || value < low || value > 50) return null;
    return (value * 1000).round();
  }

  /// Fahrzeug oder Immobilie: beim Anlegen die gewählte Art, sonst die des Kontos.
  String get _assetKind => _isNew ? _kind : (widget.assetKind ?? 'fahrzeug');

  String get _lossError => _assetKind == 'immobilie'
      ? 'Erlaubt sind −20 bis 50 %.'
      : 'Der Wertverlust muss zwischen 0 und 50 liegen.';

  static const _assetKinds = {'fahrzeug', 'immobilie'};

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
    if (_appearance.currentState?.busy == true) return;
    final presentation =
        _appearance.currentState?.changes ?? const <String, dynamic>{};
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
      if (_assetKinds.contains(_kind) && _loss.text.trim().isNotEmpty) {
        loss = _lossMilli(_loss.text, _kind);
        if (loss == null) {
          setState(() => _error = _lossError);
          return;
        }
      }
      final details = _assetKinds.contains(_kind) ? _details.text.trim() : '';
      await _finish(
        value == null && loss == null && details.isEmpty
            ? widget.controller.createAccount(
                name,
                _kind,
                presentation: presentation,
              )
            : widget.controller.createAccountWithValue(
                name,
                _kind,
                valueCents: value,
                depreciationMilli: loss,
                assetDetails: details.isEmpty ? null : details,
                presentation: presentation,
              ),
        'Konto angelegt.',
      );
      return;
    }
    final changes = <String, dynamic>{...presentation};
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
    if (widget.vehicle) {
      final text = _loss.text.trim();
      final loss = text.isEmpty ? 0 : _lossMilli(text, _assetKind);
      if (loss == null) {
        setState(() => _error = _lossError);
        return;
      }
      if (loss != (widget.depreciationMilli ?? 0)) {
        changes['depreciation_milli'] = loss == 0 ? null : loss;
      }
      final details = _details.text.trim();
      if (details != (widget.assetDetails ?? '')) {
        changes['asset_details'] = details.isEmpty ? null : details;
      }
    }
    if (widget.loan && _assetId != widget.loanAssetId) {
      changes['loan_asset_id'] = _assetId;
    }
    if (widget.overdraft) {
      final limitText = _odLimit.text.trim();
      final limit = limitText.isEmpty || limitText == '0'
          ? 0
          : parseAmountToCents(limitText);
      if (limit == null) {
        setState(() => _error = 'Bitte gib den Dispo-Rahmen als Betrag ein.');
        return;
      }
      if (limit != (widget.overdraftCents ?? 0)) {
        changes['overdraft_cents'] = limit == 0 ? null : limit;
      }
      final rateText = _odRate.text.trim().replaceAll('%', '').trim();
      final rate = rateText.isEmpty ? null : _rateMilli(rateText);
      if (rateText.isNotEmpty && rate == null) {
        setState(() => _error = 'Der Dispozins muss zwischen 0 und 30 liegen.');
        return;
      }
      if (rate != widget.overdraftRateMilli) {
        changes['overdraft_rate_milli'] = rate;
      }
      if (_warn != widget.forecastWarn) {
        changes['forecast_warn'] = _warn;
      }
      final everyText = _every.text.trim();
      final every = everyText.isEmpty
          ? null
          : everyText == '0'
          ? 0
          : parseAmountToCents(everyText);
      if (everyText.isNotEmpty && every == null) {
        setState(
          () => _error = 'Bitte gib die Ausgaben im Monat als Betrag ein.',
        );
        return;
      }
      if (every != widget.everydayOverrideCents) {
        changes['everyday_override_cents'] = every;
      }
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
    keyboardType: const TextInputType.numberWithOptions(
      decimal: true,
      signed: true,
    ),
    decoration: InputDecoration(
      labelText: 'Wertverlust pro Jahr',
      helperText: _assetKind == 'immobilie'
          ? 'Negativ für Wertsteigerung, z. B. −2 %.'
          : 'Der Wert sinkt jeden Monat ein Stück, z. B. 15 % im Jahr.',
      suffixText: '%',
    ),
  );

  Widget _detailsField() => TextField(
    controller: _details,
    enabled: !_saving,
    maxLength: 300,
    maxLines: 2,
    minLines: 1,
    decoration: InputDecoration(
      labelText: 'Beschreibung für die Marktwert-Schätzung',
      helperText: _assetKind == 'immobilie'
          ? 'z. B. Wohnung, 80 m², Baujahr 1995, Krefeld'
          : 'z. B. VW Golf 8, Baujahr 2022, 35.000 km',
      counterText: '',
    ),
  );

  /// Fahrzeuge und Immobilien, an denen ein Kredit hängen kann.
  List<({int id, String name})> get _assetOptions {
    final accounts = widget.controller.overviewData?['accounts'];
    return [
      if (accounts is List)
        for (final a in accounts.whereType<Map>())
          if (_assetKinds.contains(a['type']) && a['id'] is int)
            (id: a['id'] as int, name: a['name']?.toString() ?? ''),
    ];
  }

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

  /// Wie „Konto löschen“ im Web: mit allen Buchungen, nach ausdrücklicher Rückfrage.
  Future<void> _delete() async {
    final id = widget.accountId;
    if (id == null) return;
    final sure = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('Konto löschen?'),
        content: Text(
          '„${widget.name}“ wird mit allen Buchungen gelöscht. Das lässt '
          'sich nicht rückgängig machen. Nur ausblenden behält die Buchungen.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(dialogContext).pop(false),
            child: const Text('Abbrechen'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(dialogContext).pop(true),
            child: const Text('Endgültig löschen'),
          ),
        ],
      ),
    );
    if (sure != true || !mounted) return;
    await _finish(
      widget.controller
          .request('DELETE', '/api/v1/accounts/$id', reload: true)
          .then((r) => r.error),
      'Konto gelöscht.',
    );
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
          'mit. Die Buchungen bleiben erhalten; einblenden lässt es sich unter '
          '„Verwaltung → Konten & Import“.',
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
    final accounts =
        widget.controller.overviewData?['accounts'] as List? ?? const [];
    final account =
        accounts
            .whereType<Map<String, dynamic>>()
            .where((account) => account['id'] == widget.accountId)
            .firstOrNull ??
        const <String, dynamic>{};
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
              if (_assetKinds.contains(_kind)) ...[
                const SizedBox(height: 12),
                _lossField(),
                const SizedBox(height: 12),
                _detailsField(),
              ],
              const SizedBox(height: 8),
              Text(
                _valueKinds.contains(_kind)
                    ? 'Den aktuellen Wert trägst du von Hand ein.'
                    : 'Das Konto hat keinen Bankabruf. Umsätze trägst du von '
                          'Hand ein oder importierst sie aus einem Kontoauszug.',
                style: textTheme.bodySmall,
              ),
            ],
            if (widget.controller.canCustomizeAccounts) ...[
              const SizedBox(height: 12),
              AccountAppearanceEditor(
                key: _appearance,
                controller: widget.controller,
                kind: _isNew ? _kind : (account['type'] as String? ?? 'giro'),
                account: account,
                enabled: !_saving,
              ),
            ],
            if (!_isNew && widget.vehicle) ...[
              const SizedBox(height: 12),
              _lossField(),
              const SizedBox(height: 12),
              _detailsField(),
            ],
            if (!_isNew && widget.overdraft) ...[
              const SizedBox(height: 12),
              TextField(
                controller: _odLimit,
                enabled: !_saving,
                keyboardType: const TextInputType.numberWithOptions(
                  decimal: true,
                ),
                decoration: const InputDecoration(
                  labelText: 'Dispo-Rahmen (leer: keiner)',
                  suffixText: '€',
                ),
              ),
              const SizedBox(height: 12),
              TextField(
                controller: _odRate,
                enabled: !_saving,
                keyboardType: const TextInputType.numberWithOptions(
                  decimal: true,
                ),
                decoration: const InputDecoration(
                  labelText: 'Dispozins pro Jahr',
                  suffixText: '%',
                ),
              ),
              const SizedBox(height: 8),
              Text(
                'Steht im Kontoauszug oder im Online-Banking. Kassensturz '
                'zeigt dann, was noch verfügbar ist und was ein Minus kostet, '
                'und warnt, wenn das Konto bis zum nächsten Gehalt ins Minus '
                'rutscht.',
                style: textTheme.bodySmall,
              ),
              const SizedBox(height: 12),
              TextField(
                controller: _every,
                enabled: !_saving,
                keyboardType: const TextInputType.numberWithOptions(
                  decimal: true,
                ),
                decoration: const InputDecoration(
                  labelText: 'Ausgaben im Monat (leer: automatisch)',
                  helperText:
                      'Für Konten, die du von Hand auffüllst; 0: keine.',
                  suffixText: '€',
                ),
              ),
              SwitchListTile(
                contentPadding: EdgeInsets.zero,
                value: _warn,
                onChanged: _saving ? null : (on) => setState(() => _warn = on),
                title: const Text('Warnen, wenn es ins Minus rutscht'),
                subtitle: const Text(
                  'Aus für Konten, die du von Hand auffüllst. Ein Minus '
                  'heute meldet Kassensturz trotzdem.',
                ),
              ),
            ],
            if (!_isNew && widget.loan && _assetOptions.isNotEmpty) ...[
              const SizedBox(height: 12),
              DropdownButtonFormField<int>(
                initialValue: _assetId ?? 0,
                decoration: const InputDecoration(
                  labelText: 'Sachwert dahinter',
                ),
                items: [
                  const DropdownMenuItem(value: 0, child: Text('Keiner')),
                  for (final option in _assetOptions)
                    DropdownMenuItem(
                      value: option.id,
                      child: Text(option.name),
                    ),
                ],
                onChanged: _saving
                    ? null
                    : (value) =>
                          setState(() => _assetId = value == 0 ? null : value),
              ),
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
            if (!_isNew && widget.controller.canDeleteAccounts)
              Center(
                child: TextButton(
                  onPressed: _saving ? null : _delete,
                  style: TextButton.styleFrom(
                    foregroundColor: KlarColors.of(context).warn,
                  ),
                  child: const Text('Konto löschen'),
                ),
              ),
          ],
        ),
      ),
    );
  }
}
