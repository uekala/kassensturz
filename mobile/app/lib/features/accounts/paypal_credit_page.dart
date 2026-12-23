import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/formatting.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/networking/mobile_models.dart';
import '../../core/widgets/klar_widgets.dart';

const _path = '/api/v1/paypal-credit';

List<Map<String, dynamic>> _maps(Object? raw) => [
  if (raw is List)
    for (final entry in raw.whereType<Map>()) Map<String, dynamic>.from(entry),
];

int _int(Object? value) => value is int ? value : 0;

String _euro(Object? cents) => formatEuro(_int(cents) / 100);

String _day(Object? iso) => formatShortDate('${iso ?? ''}');

String _isoDay(DateTime day) => day.toIso8601String().substring(0, 10);

String _rates(int count) => count == 1 ? '1 Rate' : '$count Raten';

/// Käufe mit PayPal „Später bezahlen“: was offen ist und wann abgebucht wird.
class PaypalCreditPage extends StatefulWidget {
  const PaypalCreditPage({required this.controller, super.key});

  final MobileConnectionController controller;

  @override
  State<PaypalCreditPage> createState() => _PaypalCreditPageState();
}

class _PaypalCreditPageState extends State<PaypalCreditPage> {
  Map<String, dynamic>? _data;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final result = await widget.controller.request('GET', _path);
    if (!mounted) return;
    setState(() {
      _error = result.error;
      _data = result.data ?? _data;
    });
  }

  Future<void> _sheet(Widget child) async {
    final changed = await showModalBottomSheet<Map<String, dynamic>>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (context) => Padding(
        padding: EdgeInsets.only(
          bottom: MediaQuery.viewInsetsOf(context).bottom,
        ),
        child: child,
      ),
    );
    if (changed != null && mounted) setState(() => _data = changed);
  }

  void _open(Map<String, dynamic> item) =>
      _sheet(_CreditSheet(controller: widget.controller, item: item));

  static String _facts(Map<String, dynamic> item) {
    final bought = 'Gekauft am ${_day(item['bought_on'])}';
    if (item['status'] == 'unclear') {
      return '$bought. Keine passende Zahlung gefunden';
    }
    if (item['status'] == 'done') {
      if (_int(item['refunded_cents']) >= _int(item['amount_cents'])) {
        return '$bought, zurückgegeben';
      }
      return _int(item['paid_count']) > 0
          ? '$bought, ${_euro(item['paid_cents'])} bezahlt'
          : '$bought, erledigt';
    }
    final due = _maps(item['due']).first;
    final late = '${due['date']}'.compareTo(_isoDay(DateTime.now())) < 0;
    final when =
        '${late ? 'fällig seit' : 'nächste Abbuchung'} ${_day(due['date'])}';
    return item['months'] is int
        ? 'Noch ${_rates(_int(item['open_count']))}, $when: ${_euro(due['cents'])}'
        : 'Ganzer Betrag, $when';
  }

  Widget _row(
    String title,
    String detail,
    String amount, {
    VoidCallback? onTap,
  }) {
    final textTheme = Theme.of(context).textTheme;
    return InkWell(
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 11),
        child: Row(
          children: [
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(title, style: textTheme.titleMedium),
                  const SizedBox(height: 2),
                  Text(detail, style: textTheme.bodySmall),
                ],
              ),
            ),
            const SizedBox(width: 12),
            Text(amount, style: textTheme.titleMedium),
          ],
        ),
      ),
    );
  }

  Widget _credit(Map<String, dynamic> item) => _row(
    '${item['payee']}',
    _facts(item),
    _euro(item[item['status'] == 'done' ? 'amount_cents' : 'open_cents']),
    onTap: () => _open(item),
  );

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    final data = _data;
    final open = _maps(data?['open']);
    final loose = _maps(data?['loose']);
    final unclear = _maps(data?['unclear']);
    final done = _maps(data?['done']);
    final accounts = _maps(data?['accounts']);
    final next = data?['next'];
    return Scaffold(
      appBar: AppBar(title: const Text('PayPal später bezahlen')),
      body: SafeArea(
        child: data == null
            ? Center(
                child: _error == null
                    ? const CircularProgressIndicator()
                    : Padding(
                        padding: const EdgeInsets.all(24),
                        child: Text(_error!, textAlign: TextAlign.center),
                      ),
              )
            : RefreshIndicator(
                onRefresh: _load,
                child: ListView(
                  physics: const AlwaysScrollableScrollPhysics(),
                  padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
                  children: [
                    AmountHeadline(
                      label: 'Noch offen',
                      amount: _euro(data['open_cents']),
                      size: 36,
                    ),
                    const SizedBox(height: 6),
                    Text(
                      [
                        if (next is Map)
                          'Nächste Abbuchung am ${_day(next['date'])}: '
                              '${_euro(next['cents'])}.',
                        'Offene Beträge zählen in der Prognose.',
                      ].join(' '),
                      style: textTheme.bodyMedium,
                    ),
                    const SizedBox(height: 12),
                    if (open.isEmpty)
                      const QuietMessage(
                        'Aus bekannten Käufen ist nichts offen.',
                      ),
                    for (final item in open) _credit(item),
                    if (loose.isNotEmpty) ...[
                      const SizedBox(height: 18),
                      const SectionTitle('Raten ohne bekannten Kauf'),
                      for (final series in loose)
                        _row(
                          'Monatsrate seit ${_day(series['since'])}',
                          '${series['count']} gezahlt, nächste etwa am '
                              '${_day(series['next_on'])}. Wie viele noch '
                              'kommen, ist nicht bekannt.',
                          _euro(series['rate_cents']),
                        ),
                    ],
                    if (unclear.isNotEmpty) ...[
                      const SizedBox(height: 18),
                      const SectionTitle('Unklar'),
                      const SizedBox(height: 4),
                      Text(
                        'Diese Käufe zählen nicht in der Prognose. Trag den '
                        'Ratenplan ein oder hake sie ab.',
                        style: textTheme.bodySmall,
                      ),
                      for (final item in unclear) _credit(item),
                    ],
                    if (done.isNotEmpty) ...[
                      const SizedBox(height: 10),
                      ExpansionTile(
                        tilePadding: EdgeInsets.zero,
                        shape: const Border(),
                        title: Text('Erledigt (${done.length})'),
                        children: [for (final item in done) _credit(item)],
                      ),
                    ],
                    const SizedBox(height: 14),
                    if (accounts.isNotEmpty)
                      OutlinedButton(
                        onPressed: () => _sheet(
                          _NewCreditSheet(
                            controller: widget.controller,
                            accounts: accounts,
                          ),
                        ),
                        child: const Text('Kauf eintragen'),
                      ),
                    if (_error != null)
                      Text(_error!, style: TextStyle(color: klar.warn)),
                    const SizedBox(height: 10),
                    Text(
                      '${data['last_report'] is String ? 'Letzter Kauf aus einem Bericht: ${_day(data['last_report'])}. ' : ''}'
                      'Neue Käufe nennt nur der Aktivitätsbericht von PayPal '
                      '(CSV). Importier ihn ab und zu in dein PayPal-Konto, '
                      'oder trag den Kauf hier ein. Die Zahlungen erkennt '
                      'Kassensturz selbst.',
                      style: textTheme.bodySmall,
                    ),
                  ],
                ),
              ),
      ),
    );
  }
}

/// Gemeinsames der beiden Fenster: Ratenplan lesen und senden.
abstract class _PlanState<T extends StatefulWidget> extends State<T> {
  final rate = TextEditingController();
  final months = TextEditingController();
  bool busy = false;
  String? error;

  MobileConnectionController get controller;

  @override
  void dispose() {
    rate.dispose();
    months.dispose();
    super.dispose();
  }

  void fail(String message) => setState(() => error = message);

  /// Rate und Anzahl; leer heißt ohne Plan. Null bei einer falschen Angabe.
  Map<String, dynamic>? readPlan() {
    if (rate.text.trim().isEmpty && months.text.trim().isEmpty) {
      return {'rate_cents': null, 'months': null};
    }
    final cents = parseAmountToCents(rate.text.trim());
    final count = int.tryParse(months.text.trim());
    if (cents == null || cents <= 0) {
      fail('Bitte gib die Monatsrate ein.');
      return null;
    }
    if (count == null || count < 1 || count > 60) {
      fail('Bitte gib eine Anzahl von 1 bis 60 Raten ein.');
      return null;
    }
    return {'rate_cents': cents, 'months': count};
  }

  Future<void> send(
    String method,
    String path, [
    Map<String, dynamic>? body,
  ]) async {
    setState(() {
      busy = true;
      error = null;
    });
    final result = await controller.request(
      method,
      path,
      body: body,
      reload: true,
    );
    if (!mounted) return;
    if (result.error == null) {
      Navigator.of(context).pop(result.data);
      return;
    }
    setState(() {
      busy = false;
      error = result.error;
    });
  }

  List<Widget> planFields() => [
    TextField(
      controller: rate,
      enabled: !busy,
      keyboardType: const TextInputType.numberWithOptions(decimal: true),
      decoration: const InputDecoration(
        labelText: 'Monatsrate',
        suffixText: '€',
      ),
    ),
    const SizedBox(height: 10),
    TextField(
      controller: months,
      enabled: !busy,
      keyboardType: TextInputType.number,
      decoration: const InputDecoration(
        labelText: 'Anzahl der Raten insgesamt',
      ),
    ),
    const SizedBox(height: 10),
  ];

  Widget frame(List<Widget> children) => SafeArea(
    child: SingleChildScrollView(
      padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        mainAxisSize: MainAxisSize.min,
        children: [
          ...children,
          if (error != null)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Text(
                error!,
                style: TextStyle(color: KlarColors.of(context).warn),
              ),
            ),
        ],
      ),
    ),
  );
}

class _CreditSheet extends StatefulWidget {
  const _CreditSheet({required this.controller, required this.item});

  final MobileConnectionController controller;
  final Map<String, dynamic> item;

  @override
  State<_CreditSheet> createState() => _CreditSheetState();
}

class _CreditSheetState extends _PlanState<_CreditSheet> {
  bool _confirmDelete = false;

  @override
  MobileConnectionController get controller => widget.controller;

  String get _itemPath => '$_path/${widget.item['id']}';

  @override
  void initState() {
    super.initState();
    if (widget.item['months'] case final int count) {
      months.text = '$count';
      rate.text = (_int(widget.item['rate_cents']) / 100)
          .toStringAsFixed(2)
          .replaceAll('.', ',');
    }
  }

  void _savePlan() {
    final plan = readPlan();
    if (plan != null) send('PATCH', _itemPath, plan);
  }

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final item = widget.item;
    final done = item['status'] == 'done';
    final months = item['months'];
    return frame([
      Text('${item['payee']}', style: textTheme.titleLarge),
      const SizedBox(height: 6),
      Text(
        [
          'Gekauft am ${_day(item['bought_on'])} für ${_euro(item['amount_cents'])}.',
          if (_int(item['refunded_cents']) > 0)
            'Zurückgegeben: ${_euro(item['refunded_cents'])}.',
          'Bezahlt: ${_euro(item['paid_cents'])}'
              '${months is int ? ' in ${item['paid_count']} von ${_rates(months)}' : ''}.',
          if (!done) 'Offen: ${_euro(item['open_cents'])}.',
        ].join('\n'),
        style: textTheme.bodyMedium,
      ),
      if (item['status'] == 'open') ...[
        const SizedBox(height: 12),
        Text('Kommende Abbuchungen', style: textTheme.titleSmall),
        for (final due in _maps(item['due']))
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 4),
            child: Row(
              children: [
                Expanded(child: Text(_day(due['date']))),
                Text(_euro(due['cents'])),
              ],
            ),
          ),
      ],
      if (!done) ...[
        const SizedBox(height: 12),
        Text(
          item['planned'] == true
              ? 'Den Ratenplan hast du eingetragen.'
              : months is int
              ? 'Den Ratenplan hat Kassensturz aus den Zahlungen erkannt.'
              : 'Ohne Ratenplan rechnet Kassensturz mit dem ganzen Betrag '
                    '30 Tage nach dem Kauf.',
          style: textTheme.bodySmall,
        ),
        const SizedBox(height: 8),
        ...planFields(),
        FilledButton(
          onPressed: busy ? null : _savePlan,
          child: const Text('Ratenplan speichern'),
        ),
        const SizedBox(height: 6),
        OutlinedButton(
          onPressed: busy
              ? null
              : () => send('PATCH', _itemPath, {'closed': true}),
          child: const Text('Ist bezahlt'),
        ),
        if (item['manual'] == true)
          TextButton(
            onPressed: busy
                ? null
                : () => _confirmDelete
                      ? send('DELETE', _itemPath)
                      : setState(() => _confirmDelete = true),
            child: Text(_confirmDelete ? 'Wirklich löschen?' : 'Löschen'),
          ),
      ],
      if (item['closed'] == true) ...[
        const SizedBox(height: 12),
        OutlinedButton(
          onPressed: busy
              ? null
              : () => send('PATCH', _itemPath, {'closed': false}),
          child: const Text('Wieder öffnen'),
        ),
      ],
    ]);
  }
}

class _NewCreditSheet extends StatefulWidget {
  const _NewCreditSheet({required this.controller, required this.accounts});

  final MobileConnectionController controller;
  final List<Map<String, dynamic>> accounts;

  @override
  State<_NewCreditSheet> createState() => _NewCreditSheetState();
}

class _NewCreditSheetState extends _PlanState<_NewCreditSheet> {
  final _payee = TextEditingController();
  final _amount = TextEditingController();
  late int _account = _int(widget.accounts.first['id']);
  DateTime _bought = DateTime.now();

  @override
  MobileConnectionController get controller => widget.controller;

  @override
  void dispose() {
    _payee.dispose();
    _amount.dispose();
    super.dispose();
  }

  Future<void> _pickDay() async {
    final now = DateTime.now();
    final day = await showDatePicker(
      context: context,
      initialDate: _bought,
      firstDate: DateTime(now.year - 4),
      lastDate: now,
    );
    if (day != null && mounted) setState(() => _bought = day);
  }

  void _save() {
    final cents = parseAmountToCents(_amount.text.trim());
    if (_payee.text.trim().isEmpty) {
      return fail('Bitte gib an, wo du gekauft hast.');
    }
    if (cents == null || cents <= 0) return fail('Bitte gib einen Betrag ein.');
    final plan = readPlan();
    if (plan == null) return;
    send('POST', _path, {
      'account_id': _account,
      'payee': _payee.text.trim(),
      'bought_on': _isoDay(_bought),
      'amount_cents': cents,
      ...plan,
    });
  }

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    return frame([
      Text('PayPal-Kauf eintragen', style: textTheme.titleLarge),
      const SizedBox(height: 4),
      Text(
        'Für einen Kauf, der in keinem importierten Bericht steht. Kommt der '
        'Bericht später dazu, ersetzt er diesen Eintrag.',
        style: textTheme.bodySmall,
      ),
      if (widget.accounts.length > 1)
        Wrap(
          spacing: 8,
          children: [
            for (final account in widget.accounts)
              ChoiceChip(
                label: Text('${account['name']}'),
                selected: _account == account['id'],
                onSelected: (_) =>
                    setState(() => _account = _int(account['id'])),
              ),
          ],
        ),
      const SizedBox(height: 12),
      TextField(
        controller: _payee,
        enabled: !busy,
        maxLength: 80,
        decoration: const InputDecoration(labelText: 'Gekauft bei'),
      ),
      TextField(
        controller: _amount,
        enabled: !busy,
        keyboardType: const TextInputType.numberWithOptions(decimal: true),
        decoration: const InputDecoration(labelText: 'Betrag', suffixText: '€'),
      ),
      const SizedBox(height: 10),
      OutlinedButton.icon(
        onPressed: busy ? null : _pickDay,
        icon: const Icon(Icons.calendar_today_outlined),
        label: Text('Gekauft am ${formatDate(_bought)}'),
      ),
      const SizedBox(height: 14),
      ...planFields(),
      Text(
        'Ohne Raten gilt der ganze Betrag als 30 Tage nach dem Kauf fällig.',
        style: textTheme.bodySmall,
      ),
      const SizedBox(height: 10),
      FilledButton(
        onPressed: busy ? null : _save,
        child: const Text('Speichern'),
      ),
    ]);
  }
}
