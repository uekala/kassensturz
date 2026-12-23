import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/formatting.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/widgets/klar_widgets.dart';
import 'account_value_sheet.dart';
import 'debt_plan_page.dart';
import 'loan_create_sheet.dart';
import 'loan_sheet.dart';

/// Wie lange etwas noch dauert, in Jahren und Monaten.
String loanSpan(int months) {
  final years = months ~/ 12;
  final rest = months % 12;
  final parts = [
    if (years > 0) '$years ${years == 1 ? 'Jahr' : 'Jahre'}',
    if (rest > 0) '$rest ${rest == 1 ? 'Monat' : 'Monate'}',
  ];
  return parts.isEmpty ? 'sofort' : parts.join(' und ');
}

/// Monat und Jahr eines Datums vom Server, etwa „06/2029“.
String loanMonthYear(String value) {
  final date = DateTime.tryParse(value);
  if (date == null) return value;
  return '${date.month.toString().padLeft(2, '0')}/${date.year}';
}

int _int(Object? value) => value is int ? value : 0;

/// Alle Kredite auf einen Blick: was noch offen ist, was monatlich abgeht und
/// wann alles abbezahlt ist. Ein Tipp öffnet den Tilgungsplan.
class LoansPage extends StatefulWidget {
  const LoansPage({required this.controller, super.key});

  final MobileConnectionController controller;

  @override
  State<LoansPage> createState() => _LoansPageState();
}

class _LoansPageState extends State<LoansPage> {
  Map<String, dynamic>? _data;
  String? _error;
  Object? _seenOverview;

  @override
  void initState() {
    super.initState();
    _seenOverview = widget.controller.overviewData;
    widget.controller.addListener(_onController);
    _load();
  }

  @override
  void dispose() {
    widget.controller.removeListener(_onController);
    super.dispose();
  }

  /// Nach jeder Änderung (Restschuld, Zins, neuer Kredit) lädt der Controller
  /// die Übersicht neu; dann auch diese Seite.
  void _onController() {
    final overview = widget.controller.overviewData;
    if (identical(overview, _seenOverview)) return;
    _seenOverview = overview;
    _load();
  }

  Future<void> _load() async {
    final result = await widget.controller.readOnce((api) => api.loans());
    if (!mounted) return;
    setState(() {
      if (result.data != null) _data = result.data;
      _error = result.error;
    });
  }

  Future<void> _create() async {
    await showLoanCreateSheet(context, controller: widget.controller);
    if (mounted) await _load();
  }

  void _open(Map<String, dynamic> item) {
    final controller = widget.controller;
    final id = _int(item['id']);
    final name = item['name']?.toString() ?? 'Kredit';
    showLoanSheet(
      context,
      controller: controller,
      accountId: id,
      name: name,
      onEditValue: controller.canEditAccountValues
          ? () => showAccountValueSheet(
              context,
              controller: controller,
              accountId: id,
              name: name,
              loan: true,
              currentCents: item['entered_cents'] is int
                  ? -(item['entered_cents'] as int)
                  : null,
            )
          : null,
    ).then((_) {
      if (mounted) _load();
    });
  }

  @override
  Widget build(BuildContext context) {
    final controller = widget.controller;
    final data = _data;
    final items = data?['items'] is List
        ? (data!['items'] as List)
              .whereType<Map>()
              .map(Map<String, dynamic>.from)
              .toList()
        : const <Map<String, dynamic>>[];
    final textTheme = Theme.of(context).textTheme;
    return Scaffold(
      appBar: AppBar(title: const Text('Kredite')),
      floatingActionButton: controller.canCreateLoans
          ? FloatingActionButton.extended(
              onPressed: _create,
              icon: const Icon(Icons.add_rounded),
              label: const Text('Kredit anlegen'),
            )
          : null,
      body: RefreshIndicator(
        onRefresh: _load,
        child: ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: const EdgeInsets.fromLTRB(20, 8, 20, 96),
          children: [
            if (data == null && _error == null)
              const Padding(
                padding: EdgeInsets.only(top: 40),
                child: Center(child: CircularProgressIndicator()),
              )
            else if (data == null)
              QuietMessage(_error!)
            else if (items.isEmpty) ...[
              ..._empty(context),
              ...overdraftSection(context, data['overdrafts']),
            ] else ...[
              ..._headline(context, data, items),
              const SizedBox(height: 20),
              if (controller.canPlanDebts) ...[
                LinkTile(
                  icon: Icons.flag_outlined,
                  title: 'Schuldenplan',
                  subtitle: 'Was zuerst abbezahlen, und was spart das?',
                  onTap: () => Navigator.of(context).push<void>(
                    MaterialPageRoute(
                      builder: (_) => DebtPlanPage(controller: controller),
                    ),
                  ),
                ),
                const SizedBox(height: 14),
              ],
              for (final item in items)
                _LoanCard(item: item, onTap: () => _open(item)),
              ...overdraftSection(context, data['overdrafts']),
              const SizedBox(height: 6),
              Text(
                'Geschätzt mit monatlicher Verrechnung und gleichbleibendem '
                'Zins. Verbindlich ist der Auszug der Bank; trag die Restschuld '
                'ab und zu neu ein.',
                style: textTheme.bodySmall,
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
            ],
          ],
        ),
      ),
    );
  }

  List<Widget> _empty(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    return [
      const SizedBox(height: 24),
      Text('Noch kein Kredit', style: textTheme.titleLarge),
      const SizedBox(height: 8),
      Text(
        widget.controller.canCreateLoans
            ? 'Leg deinen Kredit mit Restschuld, Sollzins und Monatsrate an. '
                  'Dann siehst du hier, was noch offen ist, wie lange du noch '
                  'zahlst und wie viel du schon getilgt hast.'
            : 'Kredite legst du in der Kassensturz-Weboberfläche an: ein '
                  'Konto der Art „Kredit“ mit Restschuld, Sollzins und '
                  'Monatsrate. Dann erscheinen sie hier.',
        style: textTheme.bodyMedium,
      ),
    ];
  }

  List<Widget> _headline(
    BuildContext context,
    Map<String, dynamic> data,
    List<Map<String, dynamic>> items,
  ) {
    final payment = _int(data['payment_cents']);
    final debtFree = data['debt_free_on'];
    final note = [
      if (payment > 0) '${formatEuro(payment / 100)} Raten im Monat',
      if (debtFree is String && items.length > 1)
        'schuldenfrei ${loanMonthYear(debtFree)}',
    ].join(' · ');
    return [
      AmountHeadline(
        label: items.length == 1 ? 'Restschuld' : 'Restschuld gesamt',
        amount: formatEuro(_int(data['rest_cents']) / 100),
        note: note.isEmpty ? null : note,
        size: 40,
      ),
      if (_int(data['interest_cents']) > 0) ...[
        const SizedBox(height: 4),
        Text(
          'Bis zum Ende fallen noch etwa '
          '${formatEuro(_int(data['interest_cents']) / 100)} Zinsen an.',
          style: Theme.of(context).textTheme.bodySmall,
        ),
      ],
    ];
  }
}

/// Girokonten mit Dispo: was davon genutzt ist und was es ungefähr kostet.
/// Zählt nicht in die Restschuld, weil ein Dispo keine Laufzeit hat.
List<Widget> overdraftSection(BuildContext context, Object? overdrafts) {
  if (overdrafts is! Map || overdrafts['items'] is! List) return const [];
  final items = (overdrafts['items'] as List)
      .whereType<Map>()
      .map(Map<String, dynamic>.from)
      .toList();
  if (items.isEmpty) return const [];
  final textTheme = Theme.of(context).textTheme;
  final klar = KlarColors.of(context);
  final used = _int(overdrafts['used_cents']);
  final interest = _int(overdrafts['interest_month_cents']);
  return [
    const SizedBox(height: 18),
    Text('Dispo', style: textTheme.titleMedium),
    const SizedBox(height: 4),
    Text(
      used > 0
          ? 'Genutzt: ${formatEuro(used / 100)}'
                '${interest > 0 ? ', kostet etwa ${formatEuro(interest / 100)} Zinsen im Monat' : ''}.'
          : 'Kein Konto ist gerade im Minus.',
      style: textTheme.bodySmall,
    ),
    const SizedBox(height: 10),
    for (final item in items)
      Padding(
        padding: const EdgeInsets.only(bottom: 10),
        child: OutlinedPanel(
          child: Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      item['name']?.toString() ?? 'Girokonto',
                      style: textTheme.titleMedium,
                    ),
                    const SizedBox(height: 3),
                    Text(overdraftDetail(item), style: textTheme.bodySmall),
                  ],
                ),
              ),
              const SizedBox(width: 10),
              Text(
                _int(item['used_cents']) > 0
                    ? formatEuro(-_int(item['used_cents']) / 100)
                    : formatEuro(0),
                style: textTheme.titleMedium?.copyWith(
                  color: _int(item['used_cents']) > 0 ? klar.warn : klar.ink,
                ),
              ),
            ],
          ),
        ),
      ),
  ];
}

/// Rahmen, was noch geht und der Zins eines Dispos in einer Zeile.
String overdraftDetail(Map<String, dynamic> item) {
  final limit = item['limit_cents'];
  final available = item['available_cents'];
  final rate = item['rate_milli'];
  final interest = item['interest_month_cents'];
  final over = _int(item['over_cents']);
  return [
    if (limit is int)
      'Rahmen ${formatEuro(limit / 100)}'
    else
      'kein Rahmen eingetragen',
    if (over > 0)
      '${formatEuro(over / 100)} darüber'
    else if (available is int)
      'noch ${formatEuro(available / 100)} frei',
    if (rate is int) '${formatPercentMilli(rate)} % Zins' else 'Zins fehlt',
    if (interest is int && interest > 0)
      'ca. ${formatEuro(interest / 100)} im Monat',
  ].join(' · ');
}

/// Was in einer Zeile fehlt, damit Kassensturz rechnen kann.
String loanMissingText(List<Object?> missing) {
  const needs = {
    'rate': 'Sollzins',
    'payment': 'Monatsrate',
    'balance': 'Restschuld',
    'end': 'Laufzeitende',
  };
  return 'Es fehlt: ${missing.map((m) => needs[m] ?? '$m').join(', ')}';
}

class _LoanCard extends StatelessWidget {
  const _LoanCard({required this.item, required this.onTap});

  final Map<String, dynamic> item;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final klar = KlarColors.of(context);
    final textTheme = Theme.of(context).textTheme;
    final rest = item['rest_cents'];
    final start = item['start_cents'];
    final paidOff = item['paid_off_cents'];
    final ready = item['ready'] == true;
    final end = item['end_date'];
    final missing = item['missing'] is List
        ? item['missing'] as List<Object?>
        : const <Object?>[];
    final missingRates = _int(item['missing_rates']);
    final lines = <(String, bool)>[];
    if (ready && item['covers_interest'] == false) {
      lines.add(('Die Rate deckt die Zinsen nicht, die Schuld wächst.', true));
    } else if (ready && end is String) {
      lines.add((
        '${formatEuro(_int(item['payment_cents']) / 100)} im Monat · fertig '
            '${loanMonthYear(end)}, noch ${loanSpan(_int(item['months']))}',
        false,
      ));
    } else if (ready) {
      lines.add(('Mit dieser Rate in mehr als 60 Jahren fertig.', true));
    }
    final term = item['term_months'];
    if (term is int && term > 0) {
      final elapsed = _int(item['elapsed_months']).clamp(0, term);
      lines.add((
        elapsed == 0
            ? 'Laufzeit ${loanSpan(term)}, gerade begonnen'
            : 'Laufzeit ${loanSpan(term)}, davon ${loanSpan(elapsed)} um',
        false,
      ));
    }
    if (ready && item['balloon_cents'] is int && end is String) {
      lines.add((
        'Schlussrate ${formatEuro(_int(item['balloon_cents']) / 100)} '
            'am ${formatShortDate(end)}',
        false,
      ));
    }
    if (!ready && missing.isNotEmpty) {
      lines.add((loanMissingText(missing), true));
    }
    if (missingRates > 0) {
      lines.add((
        missingRates == 1
            ? 'Eine Rate ist nicht gebucht.'
            : '$missingRates Raten sind nicht gebucht.',
        true,
      ));
    }
    final share = start is int && start > 0 && paidOff is int
        ? (paidOff / start).clamp(0.0, 1.0).toDouble()
        : null;
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(14),
        child: OutlinedPanel(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Text(
                      item['name']?.toString() ?? 'Kredit',
                      style: textTheme.titleMedium,
                    ),
                  ),
                  Text(
                    rest is int ? formatEuro(rest / 100) : '–',
                    style: textTheme.titleMedium,
                  ),
                  const SizedBox(width: 4),
                  Icon(Icons.chevron_right_rounded, color: klar.mutedInk),
                ],
              ),
              if (share != null && paidOff is int && paidOff > 0) ...[
                const SizedBox(height: 10),
                ThickBar(value: share),
                const SizedBox(height: 6),
                Text(
                  '${formatEuro(paidOff / 100)} getilgt seit '
                  '${formatShortDate(item['start_on']?.toString() ?? '')} '
                  '(${(share * 100).round()} %)',
                  style: textTheme.bodySmall,
                ),
              ],
              for (final (text, warn) in lines) ...[
                const SizedBox(height: 4),
                Text(
                  text,
                  style: textTheme.bodySmall?.copyWith(
                    color: warn ? klar.warn : null,
                  ),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}
