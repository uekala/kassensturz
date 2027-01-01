import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/formatting.dart';
import '../../core/networking/mobile_connection_controller.dart';
import 'new_contract_sheet.dart';

typedef _Choice = ({String key, String name, String detail});

/// Der Vertrag eines Umsatzes, mit einer Auswahl zum Ändern. Zur Wahl stehen
/// alle Verträge, auch die von anderen Konten. Darunter lässt sich aus der
/// Buchung ein neuer Vertrag anlegen. Zeigt nichts bei Umbuchungen und wenn es
/// weder Verträge gibt noch der Server neue aus Buchungen anlegt.
class ContractSection extends StatefulWidget {
  const ContractSection({
    required this.controller,
    required this.transactionId,
    super.key,
  });

  final MobileConnectionController controller;
  final int transactionId;

  @override
  State<ContractSection> createState() => _ContractSectionState();
}

class _ContractSectionState extends State<ContractSection> {
  Map<String, dynamic>? _data;
  bool _saving = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final result = await widget.controller.readOnce(
      (api) => api.transactionContract(widget.transactionId),
    );
    if (!mounted) return;
    setState(() => _data = result.data ?? _data);
  }

  List<_Choice> get _choices {
    final raw = _data?['choices'];
    return [
      if (raw is List)
        for (final item in raw.whereType<Map>())
          if (item['key'] is String)
            (
              key: item['key'] as String,
              name: item['name']?.toString() ?? 'Vertrag',
              detail: [
                if (item['amount_cents'] is int)
                  formatSignedEuro((item['amount_cents'] as int) / 100),
                if (item['interval'] != null) '${item['interval']}',
                if (item['account_name'] != null) '${item['account_name']}',
                if (item['active'] == false) 'nicht mehr abgebucht',
              ].join(' · '),
            ),
    ];
  }

  String get _label => _data?['contract_name']?.toString() ?? 'Keiner';

  String? get _origin => switch (_data?['link']) {
    'tx' => 'Von dir zugeordnet',
    'series' => 'Von dir zugeordnet, mit allen ähnlichen Buchungen',
    _ => _data?['contract_key'] == null ? null : 'Automatisch erkannt',
  };

  Future<void> _pick() async {
    final count = _data?['series_count'];
    final picked = await showModalBottomSheet<({String? key, bool series})>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (_) => _ContractPicker(
        choices: _choices,
        current: _data?['contract_key'] as String?,
        linked: _data?['link'] != null,
        seriesCount: count is int ? count : null,
      ),
    );
    if (picked == null || !mounted) return;
    final messenger = ScaffoldMessenger.of(context);
    setState(() => _saving = true);
    final error = await widget.controller.setTransactionContract(
      widget.transactionId,
      picked.key,
      series: picked.series,
    );
    if (error == null) await _load();
    if (!mounted) return;
    setState(() => _saving = false);
    messenger.showSnackBar(
      SnackBar(
        content: Text(
          error ??
              (picked.key == null
                  ? 'Zuordnung aufgehoben'
                  : 'Dem Vertrag zugeordnet'),
        ),
      ),
    );
  }

  /// Öffnet das Formular für einen neuen Vertrag, ausgefüllt vom Server.
  Future<void> _create() async {
    final messenger = ScaffoldMessenger.of(context);
    setState(() => _saving = true);
    final draft = await widget.controller.readOnce(
      (api) => api.contractDraft(widget.transactionId),
    );
    if (!mounted) return;
    setState(() => _saving = false);
    final data = draft.data;
    if (data == null) {
      messenger.showSnackBar(
        SnackBar(content: Text(draft.error ?? 'Das hat nicht geklappt.')),
      );
      return;
    }
    final done = await showNewContractSheet(
      context,
      controller: widget.controller,
      transactionId: widget.transactionId,
      draft: data,
    );
    if (done == null || !mounted) return;
    messenger.showSnackBar(SnackBar(content: Text(done)));
    await _load();
  }

  @override
  Widget build(BuildContext context) {
    final canCreate = widget.controller.canCreateContractFromTransaction;
    final canPick = _choices.isNotEmpty;
    if (_data?['assignable'] != true || (!canPick && !canCreate)) {
      return const SizedBox.shrink();
    }
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    final origin = _origin;
    return Padding(
      padding: const EdgeInsets.only(top: 14),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('Vertrag', style: textTheme.labelMedium),
          if (canPick) ...[
            const SizedBox(height: 6),
            Material(
              color: klar.surface,
              clipBehavior: Clip.antiAlias,
              shape: RoundedRectangleBorder(
                borderRadius: BorderRadius.circular(12),
                side: BorderSide(color: klar.fieldBorder, width: 1.5),
              ),
              child: InkWell(
                onTap: _saving ? null : _pick,
                child: Padding(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 14,
                    vertical: 14,
                  ),
                  child: Row(
                    children: [
                      Expanded(child: Text(_label, style: textTheme.bodyLarge)),
                      const Icon(Icons.expand_more_rounded),
                    ],
                  ),
                ),
              ),
            ),
          ],
          if (origin != null) ...[
            const SizedBox(height: 6),
            Text(origin, style: textTheme.bodySmall),
          ],
          if (canCreate) ...[
            const SizedBox(height: 8),
            OutlinedButton.icon(
              onPressed: _saving ? null : _create,
              icon: const Icon(Icons.add_rounded, size: 18),
              label: const Text('Neuen Vertrag daraus machen'),
            ),
          ],
        ],
      ),
    );
  }
}

class _ContractPicker extends StatefulWidget {
  const _ContractPicker({
    required this.choices,
    required this.current,
    required this.linked,
    required this.seriesCount,
  });

  final List<_Choice> choices;
  final String? current;

  /// Ob die bisherige Zuordnung von Hand kam und sich aufheben lässt.
  final bool linked;

  /// Weitere ähnliche Buchungen desselben Empfängers; null ohne Empfänger.
  final int? seriesCount;

  @override
  State<_ContractPicker> createState() => _ContractPickerState();
}

class _ContractPickerState extends State<_ContractPicker> {
  bool _series = false;

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final count = widget.seriesCount;
    return SafeArea(
      child: ConstrainedBox(
        constraints: BoxConstraints(
          maxHeight: MediaQuery.sizeOf(context).height * 0.8,
        ),
        child: ListView(
          shrinkWrap: true,
          padding: const EdgeInsets.only(bottom: 16),
          children: [
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16),
              child: Text('Vertrag zuordnen', style: textTheme.titleLarge),
            ),
            if (count != null)
              SwitchListTile(
                value: _series,
                onChanged: (value) => setState(() => _series = value),
                title: const Text('Auch künftige ähnliche Buchungen'),
                subtitle: Text(
                  count == 0
                      ? 'Gleicher Empfänger, ähnlicher Betrag'
                      : 'Gleicher Empfänger, ähnlicher Betrag: '
                            'jetzt $count weitere',
                ),
              ),
            if (widget.linked)
              ListTile(
                leading: const Icon(Icons.link_off_rounded),
                title: const Text('Zuordnung aufheben'),
                onTap: () =>
                    Navigator.of(context).pop((key: null, series: false)),
              ),
            for (final choice in widget.choices)
              ListTile(
                title: Text(choice.name),
                subtitle: Text(choice.detail),
                trailing: choice.key == widget.current
                    ? const Icon(Icons.check_rounded)
                    : null,
                onTap: () => Navigator.of(
                  context,
                ).pop((key: choice.key, series: _series)),
              ),
          ],
        ),
      ),
    );
  }
}
