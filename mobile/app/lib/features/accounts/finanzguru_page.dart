import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/formatting.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/widgets/klar_widgets.dart';

// Umstieg von Finanzguru wie in der Weboberfläche: Konten und Kategorien des
// Exports zuordnen, mit Kassensturz abgleichen und übernehmen.

String _text(dynamic value) => value == null ? '' : value.toString();
List<Map<String, dynamic>> _list(dynamic value) => value is List
    ? value.whereType<Map>().map(Map<String, dynamic>.from).toList()
    : const [];
int _int(dynamic value) => value is int ? value : 0;

/// „2026-06-22“ → „22.06.2026“.
String fgDate(dynamic iso) {
  final text = _text(iso);
  final parsed = DateTime.tryParse(text);
  return parsed == null ? text : formatDate(parsed);
}

const _newKinds = {
  'giro': 'Girokonto',
  'tagesgeld': 'Tagesgeld',
  'sparkonto': 'Sparkonto',
  'kreditkarte': 'Kreditkarte',
  'paypal': 'PayPal',
  'bargeld': 'Bargeld',
  'sonstiges': 'Sonstiges',
};

/// Die Wahl für ein Konto des Exports: vorhandenes Konto (Zahl), „new“ oder „skip“.
class _AccountChoice {
  _AccountChoice(this.target, this.name, this.kind);

  Object? target;
  String name;
  String kind;
}

class FinanzguruPage extends StatefulWidget {
  const FinanzguruPage({
    required this.controller,
    required this.analysis,
    super.key,
  });

  final MobileConnectionController controller;

  /// Antwort von `/api/v1/import/analyze` mit `kind: finanzguru`.
  final Map<String, dynamic> analysis;

  @override
  State<FinanzguruPage> createState() => _FinanzguruPageState();
}

class _FinanzguruPageState extends State<FinanzguruPage> {
  late Map<String, dynamic> _res = widget.analysis;
  final Map<String, _AccountChoice> _accounts = {};
  late final List<Object?> _categories;
  bool _learn = true;
  bool _busy = false;
  Map<String, dynamic>? _compare;
  Map<String, dynamic>? _done;

  @override
  void initState() {
    super.initState();
    for (final a in _list(_res['accounts'])) {
      final suggest = (a['suggest'] as Map?) ?? const {};
      _accounts[_text(a['ref'])] = _AccountChoice(
        a['target'],
        _text(suggest['name']),
        _newKinds.containsKey(suggest['kind'])
            ? _text(suggest['kind'])
            : 'sonstiges',
      );
    }
    _categories = [for (final c in _list(_res['categories'])) c['suggest']];
  }

  List<Map<String, dynamic>> _choices() => [
    for (final entry in _accounts.entries)
      {
        'ref': entry.key,
        'target': entry.value.target,
        'name': entry.value.name,
        'kind': entry.value.kind,
      },
  ];

  void _toast(String text) {
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(text)));
  }

  Future<void> _changeAccount(String ref, Object? target) async {
    setState(() {
      _accounts[ref]!.target = target;
      _busy = true;
      _compare = null;
    });
    final result = await widget.controller.request(
      'POST',
      '/api/v1/import/finanzguru/preview',
      body: {'token': _res['token'], 'accounts': _choices()},
    );
    if (!mounted) return;
    setState(() {
      _busy = false;
      if (result.data != null) _res = {..._res, ...result.data!};
    });
    if (result.error != null) _toast(result.error!);
  }

  Future<void> _runCompare() async {
    setState(() => _busy = true);
    final result = await widget.controller.request(
      'POST',
      '/api/v1/import/finanzguru/compare',
      body: {'token': _res['token'], 'accounts': _choices()},
    );
    if (!mounted) return;
    setState(() {
      _busy = false;
      _compare = result.data;
    });
    if (result.error != null) _toast(result.error!);
  }

  Future<void> _takeMissing(String ref, int count, int sumCents) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('Fehlende übernehmen?'),
        content: Text(
          '$count ${count == 1 ? 'Buchung' : 'Buchungen'} '
          '(${formatSignedEuro(sumCents / 100)}) aus Finanzguru kommen in '
          'dieses Konto, mit Kategorie und Notiz aus Finanzguru.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(dialogContext).pop(false),
            child: const Text('Abbrechen'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(dialogContext).pop(true),
            child: const Text('Übernehmen'),
          ),
        ],
      ),
    );
    if (ok != true || !mounted) return;
    setState(() => _busy = true);
    final result = await widget.controller.request(
      'POST',
      '/api/v1/import/finanzguru/missing',
      body: {
        'token': _res['token'],
        'accounts': _choices(),
        'refs': [ref],
      },
      reload: true,
    );
    if (!mounted) return;
    setState(() => _busy = false);
    if (result.error != null) {
      _toast(result.error!);
      return;
    }
    final added = _int(result.data?['added']);
    _toast('$added ${added == 1 ? 'Buchung' : 'Buchungen'} übernommen');
    await _runCompare();
  }

  Future<void> _commit(int total) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('Übernehmen?'),
        content: Text(
          '$total Buchungen aus Finanzguru werden übernommen. Was schon da '
          'ist, kommt nicht doppelt.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(dialogContext).pop(false),
            child: const Text('Abbrechen'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(dialogContext).pop(true),
            child: const Text('Übernehmen'),
          ),
        ],
      ),
    );
    if (ok != true || !mounted) return;
    setState(() => _busy = true);
    final cats = _list(_res['categories']);
    final result = await widget.controller.request(
      'POST',
      '/api/v1/import/finanzguru/commit',
      body: {
        'token': _res['token'],
        'learn': _learn,
        'accounts': _choices(),
        'categories': [
          for (var i = 0; i < cats.length; i++)
            {
              'main': cats[i]['main'],
              'sub': cats[i]['sub'],
              'target': _categories[i],
            },
        ],
      },
      reload: true,
    );
    if (!mounted) return;
    setState(() {
      _busy = false;
      _done = result.data;
    });
    if (result.error != null) _toast(result.error!);
  }

  @override
  Widget build(BuildContext context) {
    final done = _done;
    final compare = _compare;
    return Scaffold(
      appBar: AppBar(
        title: Text(
          done != null
              ? 'Umzug abgeschlossen'
              : compare != null
              ? 'Abgleich mit Finanzguru'
              : 'Von Finanzguru umziehen',
        ),
        leading: compare != null && done == null
            ? IconButton(
                tooltip: 'Zurück zur Zuordnung',
                icon: const Icon(Icons.arrow_back_rounded),
                onPressed: () => setState(() => _compare = null),
              )
            : null,
      ),
      body: done != null
          ? _DoneView(result: done)
          : compare != null
          ? FinanzguruCompareView(
              result: compare,
              onTakeMissing: _busy ? null : _takeMissing,
            )
          : _mappingView(context),
    );
  }

  Widget _mappingView(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final klar = KlarColors.of(context);
    final accounts = _list(_res['accounts']);
    final categories = _list(_res['categories']);
    final targets = _list(_res['targets']);
    final options = _list(_res['category_options']);
    final total = accounts.fold<int>(0, (sum, a) => sum + _int(a['will_add']));
    final skipped = ((_res['skipped'] as Map?) ?? const {}).entries
        .map((e) => '${e.value} ${e.key}')
        .join(', ');
    return ListView(
      padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
      children: [
        Text(
          '${_int(_res['count'])} Buchungen auf ${accounts.length} '
          '${accounts.length == 1 ? 'Konto' : 'Konten'}, vom '
          '${fgDate(_res['first'])} bis ${fgDate(_res['last'])}.',
          style: textTheme.titleMedium,
        ),
        if (skipped.isNotEmpty)
          Text('Übersprungen: $skipped.', style: textTheme.bodySmall),
        const SizedBox(height: 16),
        const SectionTitle('Konten'),
        Text(
          'Hat ein Konto schon Buchungen aus Bankabruf oder Datei, füllt der '
          'Export nur die Zeit davor auf.',
          style: textTheme.bodySmall,
        ),
        const SizedBox(height: 8),
        for (final a in accounts) ...[
          _accountPanel(context, a, targets),
          const SizedBox(height: 10),
        ],
        if (categories.isNotEmpty) ...[
          const SizedBox(height: 12),
          const SectionTitle('Kategorien'),
          Text(
            'Was du zuordnest, behält seine Kategorie. Bei „Kassensturz '
            'ordnet zu“ entscheidet Kassensturz selbst.'
            '${_int(_res['transfers']) > 0 ? ' ${_res['transfers']} Umbuchungen bleiben Umbuchungen.' : ''}',
            style: textTheme.bodySmall,
          ),
          for (var i = 0; i < categories.length; i++)
            DropdownButtonFormField<Object?>(
              key: ValueKey('fg-cat-$i-${_categories[i]}'),
              initialValue: _categories[i],
              isExpanded: true,
              decoration: InputDecoration(
                labelText:
                    '${[_text(categories[i]['main']), _text(categories[i]['sub'])].where((t) => t.isNotEmpty).join(' › ')}'
                    ' (${_int(categories[i]['count'])})',
              ),
              items: [
                const DropdownMenuItem<Object?>(
                  value: null,
                  child: Text('Kassensturz ordnet zu'),
                ),
                const DropdownMenuItem<Object?>(
                  value: 'new',
                  child: Text('Neu anlegen'),
                ),
                for (final o in options)
                  DropdownMenuItem<Object?>(
                    value: o['id'],
                    child: Text(
                      o['child'] == true
                          ? '   ${_text(o['name'])}'
                          : _text(o['name']),
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
              ],
              onChanged: _busy
                  ? null
                  : (v) => setState(() => _categories[i] = v),
            ),
          SwitchListTile(
            contentPadding: EdgeInsets.zero,
            title: const Text('Daraus lernen'),
            subtitle: const Text(
              'Was in Finanzguru verlässlich gleich zugeordnet war, gilt auch '
              'für künftige Buchungen.',
            ),
            value: _learn,
            onChanged: _busy ? null : (v) => setState(() => _learn = v),
          ),
        ],
        const SizedBox(height: 16),
        FilledButton(
          onPressed: _busy || total == 0 ? null : () => _commit(total),
          child: Text('$total Buchungen übernehmen'),
        ),
        const SizedBox(height: 8),
        OutlinedButton.icon(
          onPressed: _busy ? null : _runCompare,
          icon: const Icon(Icons.compare_arrows_rounded),
          label: const Text('Nur abgleichen'),
        ),
        const SizedBox(height: 8),
        Text(
          '„Nur abgleichen“ ändert nichts. Es zeigt, ob Kassensturz alles hat, '
          'was Finanzguru hat – dann kannst du Finanzguru kündigen.',
          style: textTheme.bodySmall?.copyWith(color: klar.mutedInk),
        ),
      ],
    );
  }

  Widget _accountPanel(
    BuildContext context,
    Map<String, dynamic> a,
    List<Map<String, dynamic>> targets,
  ) {
    final textTheme = Theme.of(context).textTheme;
    final ref = _text(a['ref']);
    final choice = _accounts[ref]!;
    final label = _text(a['label']);
    return OutlinedPanel(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(
            label.isEmpty ? _text(a['name']) : '${_text(a['name'])} · $label',
            style: textTheme.titleSmall,
          ),
          Text(
            '${_int(a['count'])} Buchungen, ${fgDate(a['first'])} bis '
            '${fgDate(a['last'])}',
            style: textTheme.bodySmall,
          ),
          DropdownButtonFormField<Object?>(
            key: ValueKey('fg-acc-$ref-${choice.target}'),
            initialValue: choice.target,
            isExpanded: true,
            decoration: const InputDecoration(labelText: 'Ziel'),
            items: [
              const DropdownMenuItem<Object?>(
                value: 'new',
                child: Text('Neues Konto anlegen'),
              ),
              for (final t in targets)
                DropdownMenuItem<Object?>(
                  value: t['id'],
                  child: Text(
                    _text(t['name']),
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
              const DropdownMenuItem<Object?>(
                value: 'skip',
                child: Text('Nicht übernehmen'),
              ),
            ],
            onChanged: _busy ? null : (v) => _changeAccount(ref, v),
          ),
          if (choice.target == 'new') ...[
            TextFormField(
              initialValue: choice.name,
              decoration: const InputDecoration(labelText: 'Name'),
              onChanged: (v) => choice.name = v,
            ),
            DropdownButtonFormField<String>(
              initialValue: choice.kind,
              decoration: const InputDecoration(labelText: 'Art'),
              items: [
                for (final k in _newKinds.entries)
                  DropdownMenuItem(value: k.key, child: Text(k.value)),
              ],
              onChanged: (v) => setState(() => choice.kind = v ?? choice.kind),
            ),
          ],
          if (choice.target is int && a['cutoff'] != null)
            Padding(
              padding: const EdgeInsets.only(top: 6),
              child: Text(
                'Dieses Konto hat Buchungen ab dem ${fgDate(a['cutoff'])}. '
                'Übernommen wird, was davor liegt: ${_int(a['will_add'])} von '
                '${_int(a['count'])}.',
                style: textTheme.bodySmall,
              ),
            ),
        ],
      ),
    );
  }
}

/// Ergebnis des Abgleichs, wie im Web.
class FinanzguruCompareView extends StatelessWidget {
  const FinanzguruCompareView({
    required this.result,
    this.onTakeMissing,
    super.key,
  });

  final Map<String, dynamic> result;

  /// Übernimmt die fehlenden Buchungen eines Kontos aus Finanzguru.
  final void Function(String ref, int count, int sumCents)? onTakeMissing;

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final klar = KlarColors.of(context);
    final ready = result['ready'] == true;
    final open = _int(result['open']);
    final accounts = _list(result['accounts']);
    return ListView(
      padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
      children: [
        Container(
          padding: const EdgeInsets.all(16),
          decoration: BoxDecoration(
            color: ready ? klar.softBrand : klar.softWarn,
            borderRadius: BorderRadius.circular(16),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                ready
                    ? 'Kassensturz hat alles, was Finanzguru hat.'
                    : 'Noch nicht so weit: $open '
                          '${open == 1 ? 'Konto braucht' : 'Konten brauchen'} '
                          'Aufmerksamkeit.',
                style: textTheme.titleSmall,
              ),
              const SizedBox(height: 4),
              Text(
                ready
                    ? 'Du kannst Finanzguru kündigen.'
                    : 'Kassensturz hat nichts geändert. Was zu tun ist, '
                          'steht beim Konto.',
                style: textTheme.bodySmall,
              ),
            ],
          ),
        ),
        const SizedBox(height: 12),
        Text(
          'Export: ${_int(result['count'])} Buchungen vom '
          '${fgDate(result['first'])} bis ${fgDate(result['last'])}. Gleiche '
          'Buchung heißt: gleicher Betrag, höchstens drei Tage auseinander.'
          '${_int(result['future']) > 0 ? ' ${result['future']} erwartete Buchungen mit Datum in der Zukunft zählen nicht.' : ''}',
          style: textTheme.bodySmall,
        ),
        const SizedBox(height: 12),
        for (final a in accounts) ...[
          _account(context, a),
          const SizedBox(height: 10),
        ],
        Text(
          'Ordnet Kassensturz ein Konto falsch oder gar nicht zu, oder '
          'brauchst du ein Konto nicht mehr: Geh zurück, wähle beim Konto das '
          'Ziel oder „Nicht übernehmen“ und gleiche noch einmal ab.',
          style: textTheme.bodySmall?.copyWith(color: klar.mutedInk),
        ),
      ],
    );
  }

  Widget _account(BuildContext context, Map<String, dynamic> a) {
    final textTheme = Theme.of(context).textTheme;
    final klar = KlarColors.of(context);
    final problems = (a['problems'] as List?)?.map(_text).toList() ?? [];
    final missing = _list(a['missing']);
    final window = a['window'] as Map?;
    final balance = a['balance'] as Map?;
    final skip = a['target'] == 'skip';
    final where = skip
        ? 'nicht geprüft'
        : a['account'] != null
        ? '→ ${_text(a['account'])}'
              '${a['automatic'] == true
                  ? ', ruft selbst ab'
                  : a['file'] == true
                  ? ', per Datei gepflegt'
                  : a['manual'] == true
                  ? ', von Hand geführt'
                  : ''}'
        : '';
    return OutlinedPanel(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(
            '${problems.isNotEmpty
                ? '⚠ '
                : skip
                ? ''
                : '✓ '}${_text(a['name'])}',
            style: textTheme.titleSmall,
          ),
          if (_text(a['label']).isNotEmpty || where.isNotEmpty)
            Text(
              [_text(a['label']), where].where((t) => t.isNotEmpty).join(' '),
              style: textTheme.bodySmall,
            ),
          if (window != null)
            Text(
              'Verglichen: ${fgDate(window['from'])} bis '
              '${fgDate(window['to'])}'
              '${a['last_own'] != null ? ', letzte eigene Buchung ${fgDate(a['last_own'])}' : ''}.',
              style: textTheme.bodySmall?.copyWith(color: klar.mutedInk),
            ),
          if (balance != null)
            Text(
              'Kontostand am ${fgDate(balance['date'])}: Finanzguru '
              '${formatSignedEuro(_int(balance['finanzguru_cents']) / 100)}, '
              'Kassensturz '
              '${balance['kassensturz_cents'] is int ? formatSignedEuro(_int(balance['kassensturz_cents']) / 100) : '–'}'
              '${_int(balance['difference_cents']) != 0 ? ' (${formatSignedEuro(_int(balance['difference_cents']) / 100)})' : ''}.',
              style: textTheme.bodySmall,
            ),
          if (balance != null && balance['shift'] is Map)
            Text(
              'Das ist ${_text((balance['shift'] as Map)['counterparty']).isEmpty ? 'eine Buchung' : _text((balance['shift'] as Map)['counterparty'])} '
              '(${formatSignedEuro(_int((balance['shift'] as Map)['amount_cents']) / 100)}): '
              'Kassensturz bucht sie am ${fgDate((balance['shift'] as Map)['date'])}, '
              'Finanzguru auf der anderen Seite des Stichtags. Es fehlt nichts.',
              style: textTheme.bodySmall?.copyWith(color: klar.mutedInk),
            ),
          if (balance != null && balance['later'] is Map)
            Text(
              'Am ${fgDate((balance['later'] as Map)['date'])} stimmen beide '
              'überein (${formatSignedEuro(_int((balance['later'] as Map)['cents']) / 100)}). '
              'Der Unterschied davor kommt von Gegenbuchungen, die den '
              'Kontostand bei der Bank nicht ändern; es fehlt nichts.',
              style: textTheme.bodySmall?.copyWith(color: klar.mutedInk),
            ),
          for (final p in problems)
            Padding(
              padding: const EdgeInsets.only(top: 4),
              child: Text(
                '• $p',
                style: textTheme.bodySmall?.copyWith(color: klar.warn),
              ),
            ),
          if (missing.isNotEmpty) ...[
            const SizedBox(height: 8),
            Text(
              'Fehlt in Kassensturz'
              '${_int(a['missing_count']) > missing.length ? ' (die ersten ${missing.length} von ${a['missing_count']})' : ''}',
              style: textTheme.labelLarge,
            ),
            for (final m in missing)
              EntryRow(
                title: _text(m['counterparty']).isEmpty
                    ? 'Ohne Empfänger'
                    : _text(m['counterparty']),
                detail: fgDate(m['date']),
                amount: formatSignedEuro(_int(m['amount_cents']) / 100),
                positive: _int(m['amount_cents']) > 0,
              ),
            if (a['target'] is int && onTakeMissing != null) ...[
              const SizedBox(height: 8),
              Text(
                'Liefert die Bank diese Buchungen nicht (etwa PayPal-Käufe '
                'mit „Später bezahlen“), kannst du sie aus Finanzguru '
                'übernehmen.',
                style: textTheme.bodySmall?.copyWith(color: klar.mutedInk),
              ),
              const SizedBox(height: 6),
              OutlinedButton(
                onPressed: () => onTakeMissing!(
                  _text(a['ref']),
                  _int(a['missing_count']),
                  _int(a['missing_sum_cents']),
                ),
                child: Text(
                  '${_int(a['missing_count'])} fehlende übernehmen '
                  '(${formatSignedEuro(_int(a['missing_sum_cents']) / 100)})',
                ),
              ),
            ],
          ],
          if (_int(a['funding_count']) > 0)
            Text(
              '${a['funding_count']} Gutschriften aus Finanzguru übergangen: '
              'Das sind die Abbuchungen vom Bankkonto, mit denen PayPal einen '
              'Kauf bezahlt. Kassensturz hat den Kauf selbst.',
              style: textTheme.bodySmall?.copyWith(color: klar.mutedInk),
            ),
          if (_int(a['fee_count']) > 0)
            Text(
              '${a['fee_count']} '
              '${_int(a['fee_count']) == 1 ? 'Geldeingang hat' : 'Geldeingänge haben'} '
              'Kassensturz nach Abzug der PayPal-Gebühr; Finanzguru zeigt den '
              'Betrag vor der Gebühr.',
              style: textTheme.bodySmall?.copyWith(color: klar.mutedInk),
            ),
          if (_int(a['installment_count']) > 0)
            Text(
              '${a['installment_count']} '
              '${_int(a['installment_count']) == 1 ? 'Rate' : 'Raten'} oder '
              '„Später bezahlen“: Finanzguru bucht den Einzug als Gutschrift, '
              'Kassensturz als Zahlung an PayPal. Gleicher Betrag, nur anders '
              'herum.',
              style: textTheme.bodySmall?.copyWith(color: klar.mutedInk),
            ),
          if (_int(a['double_count']) > 0)
            Text(
              '${a['double_count']} '
              '${_int(a['double_count']) == 1 ? 'Buchung steht' : 'Buchungen stehen'} '
              'in Finanzguru doppelt (gleicher Tag, Betrag und Empfänger). '
              'Kassensturz hat sie einmal.',
              style: textTheme.bodySmall?.copyWith(color: klar.mutedInk),
            ),
          if (_int(a['extra_count']) > 0)
            Text(
              'Nur in Kassensturz: ${a['extra_count']} '
              '${_int(a['extra_count']) == 1 ? 'Buchung' : 'Buchungen'}. Das '
              'ist meist harmlos, etwa vorgemerkte Buchungen.',
              style: textTheme.bodySmall?.copyWith(color: klar.mutedInk),
            ),
        ],
      ),
    );
  }
}

class _DoneView extends StatelessWidget {
  const _DoneView({required this.result});

  final Map<String, dynamic> result;

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final accounts = _list(result['accounts']);
    final learned = _int(result['learned']);
    final created = _int(result['categories_created']);
    return ListView(
      padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
      children: [
        Text(
          '${_int(result['added'])} Buchungen übernommen.'
          '${learned > 0 ? ' $learned ${learned == 1 ? 'Zuordnung' : 'Zuordnungen'} gelernt.' : ''}'
          '${created > 0 ? ' $created ${created == 1 ? 'Kategorie' : 'Kategorien'} angelegt.' : ''}',
          style: textTheme.titleMedium,
        ),
        const SizedBox(height: 12),
        for (final a in accounts)
          EntryRow(
            title: '${_text(a['name'])}${a['created'] == true ? ' (neu)' : ''}',
            detail: [
              '${_int(a['added'])} übernommen',
              if (_int(a['skipped']) > 0) '${a['skipped']} waren schon da',
              if (_int(a['held_back']) > 0)
                '${a['held_back']} ab dem ${fgDate(a['cutoff'])} liefert die Bank',
              if (a['balance_known'] != true) 'Kontostand fehlt',
            ].join(' · '),
            amount: '',
          ),
        if (accounts.any((a) => a['balance_known'] != true))
          Text(
            'Wo der Stand fehlt: Konto unter „Konten“ öffnen und den '
            'aktuellen Kontostand eintragen.',
            style: textTheme.bodySmall,
          ),
        const SizedBox(height: 16),
        FilledButton(
          onPressed: () => Navigator.of(context).pop(),
          child: const Text('Fertig'),
        ),
      ],
    );
  }
}
