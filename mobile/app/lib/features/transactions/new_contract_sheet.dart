import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/formatting.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/networking/mobile_models.dart';

/// Ein neuer Vertrag aus einer Buchung, ausgefüllt mit dem Vorschlag [draft]
/// des Servers. Gibt nach dem Anlegen die Erfolgsmeldung zurück, sonst null.
Future<String?> showNewContractSheet(
  BuildContext context, {
  required MobileConnectionController controller,
  required int transactionId,
  required Map<String, dynamic> draft,
}) => showModalBottomSheet<String>(
  context: context,
  isScrollControlled: true,
  useSafeArea: true,
  showDragHandle: true,
  builder: (context) => Padding(
    padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
    child: NewContractSheet(
      controller: controller,
      transactionId: transactionId,
      draft: draft,
    ),
  ),
);

/// Was die Person im Formular selbst geändert hat und deshalb stehen bleibt.
enum _Field { name, amount, interval, nextDue, account, category }

class NewContractSheet extends StatefulWidget {
  const NewContractSheet({
    required this.controller,
    required this.transactionId,
    required this.draft,
    super.key,
  });

  final MobileConnectionController controller;
  final int transactionId;
  final Map<String, dynamic> draft;

  @override
  State<NewContractSheet> createState() => _NewContractSheetState();
}

class _NewContractSheetState extends State<NewContractSheet> {
  /// Die Auswahl „Keine“ bei der Kategorie.
  static const _none = 0;

  final _name = TextEditingController();
  final _amount = TextEditingController();
  final _own = <_Field>{};
  late Map<String, dynamic> _draft;
  late Set<int> _picked;
  String? _interval;
  DateTime? _next;
  int? _account;
  int _category = _none;

  /// Zählt die Vorschläge; nur die Antwort auf den letzten gilt.
  int _turn = 0;
  bool _loading = false;
  bool _saving = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _fill(widget.draft);
  }

  @override
  void dispose() {
    _name.dispose();
    _amount.dispose();
    super.dispose();
  }

  /// Übernimmt einen Vorschlag in alle Felder, die noch niemand angefasst hat.
  void _fill(Map<String, dynamic> draft) {
    _draft = draft;
    _picked = {
      widget.transactionId,
      for (final t in _bookings)
        if (t['selected'] == true) t['id'] as int,
    };
    final cents = draft['amount_cents'];
    if (!_own.contains(_Field.name)) {
      _name.text = draft['name']?.toString() ?? '';
    }
    if (!_own.contains(_Field.amount) && cents is int) {
      _amount.text = (cents.abs() / 100)
          .toStringAsFixed(2)
          .replaceAll('.', ',');
    }
    if (!_own.contains(_Field.interval)) {
      _interval = draft['interval']?.toString();
    }
    if (!_own.contains(_Field.nextDue)) {
      _next = DateTime.tryParse(draft['next_due']?.toString() ?? '');
    }
    if (!_own.contains(_Field.account)) {
      _account = draft['account_id'] as int?;
    }
    if (!_own.contains(_Field.category)) {
      _category = draft['category_id'] as int? ?? _none;
    }
  }

  List<Map<String, dynamic>> get _bookings {
    final raw = _draft['transactions'];
    return [
      if (raw is List)
        for (final item in raw.whereType<Map>())
          if (item['id'] is int) Map<String, dynamic>.from(item),
    ];
  }

  List<String> get _intervals {
    final raw = _draft['intervals'];
    return [
      if (raw is List)
        for (final item in raw) '$item',
    ];
  }

  /// Das Vorzeichen der geöffneten Buchung: Eine Ausgabe bleibt eine Ausgabe.
  bool get _income {
    for (final t in _bookings) {
      if (t['id'] == widget.transactionId && t['amount_cents'] is int) {
        return (t['amount_cents'] as int) > 0;
      }
    }
    return ((_draft['amount_cents'] as int?) ?? 0) > 0;
  }

  /// Konten, die in der Prognose zählen, dazu das vorgeschlagene.
  Map<int, String> get _accounts {
    final overview = widget.controller.overviewData?['accounts'];
    final counted = {
      if (overview is List)
        for (final a in overview.whereType<Map>())
          if (a['in_forecast'] == true) a['id'],
    };
    return {
      for (final a in widget.controller.accounts)
        if (counted.contains(a.id) ||
            a.id == _account ||
            a.id == _draft['account_id'])
          a.id: a.name,
    };
  }

  /// Oberkategorien mit ihren Unterkategorien darunter.
  Map<int, String> get _categories {
    final all = widget.controller.categories;
    final kind = _income ? 'income' : 'expense';
    bool fits(ServerCategory c) =>
        c.kind == kind || c.id == _category || c.id == _draft['category_id'];
    final shown = all.where(fits).toList();
    final ids = {for (final c in shown) c.id};
    return {
      _none: 'Keine',
      for (final top in shown)
        if (!ids.contains(top.parentId)) ...{
          top.id: top.name,
          for (final child in shown)
            if (child.parentId == top.id) child.id: '\u2003${child.name}',
        },
    };
  }

  /// Woran Kassensturz die nächste Abbuchung erkennt, in einem Satz.
  String get _futureText {
    final future = _draft['future'];
    final by = future is Map ? future['by'] : null;
    final text = switch (by) {
      'word' =>
        'Künftige Buchungen erkennt Kassensturz an '
            '„${(future as Map)['pattern']}“ im Verwendungszweck.',
      'amount' =>
        'Künftige Buchungen erkennt Kassensturz am Empfänger und am Betrag.',
      _ =>
        'Künftige Buchungen lassen sich nicht sicher zuordnen. Es zählen nur '
            'die angehakten, neue ordnest du selbst zu.',
    };
    return _draft['ended'] == true
        ? '$text Zuletzt wurde aber lange nichts gebucht: Der Vertrag gilt als '
              'beendet, außer die nächste Zahlung liegt in der Zukunft.'
        : text;
  }

  /// Andere Häkchen, anderer Vorschlag.
  Future<void> _toggle(int id, bool on) async {
    final mine = ++_turn;
    setState(() {
      on ? _picked.add(id) : _picked.remove(id);
      _loading = true;
      _error = null;
    });
    final ids = _picked.toList()..sort();
    final result = await widget.controller.readOnce(
      (api) => api.contractDraft(widget.transactionId, transactionIds: ids),
    );
    if (!mounted || mine != _turn) return;
    setState(() {
      _loading = false;
      // Ohne neuen Vorschlag gelten wieder die Häkchen des letzten.
      _fill(result.data ?? _draft);
      _error = result.error;
    });
  }

  Future<void> _pickNext() async {
    final today = DateUtils.dateOnly(DateTime.now());
    final initial = _next ?? today;
    final first = DateTime(today.year - 1);
    final last = DateTime(today.year + 5, 12, 31);
    final picked = await showDatePicker(
      context: context,
      initialDate: initial,
      firstDate: initial.isBefore(first) ? initial : first,
      lastDate: initial.isAfter(last) ? initial : last,
      helpText: 'Nächste Zahlung',
    );
    if (picked == null || !mounted) return;
    setState(() {
      _next = picked;
      _own.add(_Field.nextDue);
    });
  }

  Future<void> _save() async {
    final name = _name.text.trim();
    final cents = parseAmountToCents(_amount.text.trim());
    final problem = name.isEmpty
        ? 'Bitte gib dem Vertrag einen Namen.'
        : cents == null
        ? 'Bitte einen Betrag größer als 0 eingeben.'
        : _interval == null || _next == null
        ? 'Bitte Rhythmus und nächste Zahlung wählen.'
        : null;
    if (problem != null) {
      setState(() => _error = problem);
      return;
    }
    setState(() {
      _saving = true;
      _error = null;
    });
    final ids = _picked.toList()..sort();
    final error = await widget.controller
        .createContractFromTransaction(widget.transactionId, {
          'name': name,
          'amount_cents': _income ? cents! : -cents!,
          'interval': _interval,
          'next_due': formatIsoDate(_next!),
          'account_id': _account,
          'category_id': _category == _none ? null : _category,
          'tx_ids': ids,
        });
    if (!mounted) return;
    if (error != null) {
      setState(() {
        _saving = false;
        _error = error;
      });
      return;
    }
    Navigator.of(context).pop(
      ids.length > 1
          ? 'Vertrag angelegt, mit ${ids.length} Buchungen'
          : 'Vertrag angelegt',
    );
  }

  Widget _booking(Map<String, dynamic> t) {
    final id = t['id'] as int;
    final day = DateTime.tryParse(t['booking_date']?.toString() ?? '');
    final cents = t['amount_cents'];
    final purpose = t['purpose']?.toString() ?? '';
    final detail = [
      purpose.isEmpty ? t['counterparty'] : purpose,
      t['account_name'],
      if (t['contract_name'] != null) 'bisher bei ${t['contract_name']}',
    ].whereType<String>().where((part) => part.isNotEmpty).join(' · ');
    return CheckboxListTile(
      key: ValueKey('booking-$id'),
      contentPadding: EdgeInsets.zero,
      controlAffinity: ListTileControlAffinity.leading,
      value: _picked.contains(id),
      // Die geöffnete Buchung gehört immer dazu.
      onChanged: _saving || id == widget.transactionId
          ? null
          : (value) => _toggle(id, value ?? false),
      title: Text(
        [
          if (day != null) formatDate(day),
          if (cents is int) formatSignedEuro(cents / 100),
        ].join(', '),
      ),
      subtitle: detail.isEmpty
          ? null
          : Text(detail, maxLines: 2, overflow: TextOverflow.ellipsis),
    );
  }

  Widget _dropdown<T>({
    required String label,
    required T? value,
    required Map<T, String> options,
    required ValueChanged<T> onPicked,
  }) => DropdownButtonFormField<T>(
    initialValue: options.containsKey(value) ? value : null,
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
    onChanged: _saving
        ? null
        : (value) {
            if (value != null) setState(() => onPicked(value));
          },
  );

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
            Text('Neuer Vertrag', style: textTheme.titleLarge),
            const SizedBox(height: 8),
            Text(
              'Aus dieser Buchung ausgefüllt. Prüf die Angaben und die '
              'Buchungen darunter.',
              style: textTheme.bodySmall,
            ),
            const SizedBox(height: 14),
            TextField(
              controller: _name,
              enabled: !_saving,
              textCapitalization: TextCapitalization.sentences,
              onChanged: (_) => _own.add(_Field.name),
              decoration: const InputDecoration(labelText: 'Name'),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: _amount,
              enabled: !_saving,
              keyboardType: const TextInputType.numberWithOptions(
                decimal: true,
              ),
              onChanged: (_) => _own.add(_Field.amount),
              decoration: InputDecoration(
                labelText: _income ? 'Betrag (Einnahme)' : 'Betrag (Ausgabe)',
                suffixText: '€',
              ),
            ),
            const SizedBox(height: 12),
            _dropdown<String>(
              label: 'Rhythmus',
              value: _interval,
              options: {for (final i in _intervals) i: i},
              onPicked: (value) {
                _interval = value;
                _own.add(_Field.interval);
              },
            ),
            const SizedBox(height: 12),
            OutlinedButton.icon(
              onPressed: _saving ? null : _pickNext,
              icon: const Icon(Icons.event_rounded, size: 18),
              label: Text(
                _next == null
                    ? 'Nächste Zahlung wählen'
                    : 'Nächste Zahlung ${formatDate(_next!)}',
              ),
            ),
            const SizedBox(height: 12),
            _dropdown<int>(
              label: 'Konto',
              value: _account,
              options: _accounts,
              onPicked: (value) {
                _account = value;
                _own.add(_Field.account);
              },
            ),
            const SizedBox(height: 12),
            _dropdown<int>(
              label: 'Kategorie',
              value: _category,
              options: _categories,
              onPicked: (value) {
                _category = value;
                _own.add(_Field.category);
              },
            ),
            const SizedBox(height: 18),
            Text(
              'Welche Buchungen gehören dazu?',
              style: textTheme.titleMedium,
            ),
            for (final t in _bookings) _booking(t),
            const SizedBox(height: 8),
            Semantics(
              liveRegion: true,
              child: Text(_futureText, style: textTheme.bodySmall),
            ),
            if (_error != null) ...[
              const SizedBox(height: 8),
              Text(
                _error!,
                style: textTheme.bodySmall?.copyWith(
                  color: KlarColors.of(context).warn,
                ),
              ),
            ],
            const SizedBox(height: 16),
            FilledButton(
              // Erst speichern, wenn der Vorschlag zu den Häkchen passt.
              onPressed: _saving || _loading ? null : _save,
              child: const Text('Vertrag anlegen'),
            ),
          ],
        ),
      ),
    );
  }
}
