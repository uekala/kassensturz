import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/formatting.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/widgets/klar_widgets.dart';
import 'transfers_page.dart';

/// Öffnet die Prognose eines Girokontos mit allen Bestandteilen.
Future<void> showAccountForecastPage(
  BuildContext context, {
  required MobileConnectionController controller,
  required int accountId,
}) => Navigator.of(context).push(
  MaterialPageRoute<void>(
    builder: (_) =>
        AccountForecastPage(controller: controller, accountId: accountId),
  ),
);

int _int(Object? value) => value is int ? value : 0;

List<Map<String, dynamic>> _maps(Object? value) => value is List
    ? value.whereType<Map>().map(Map<String, dynamic>.from).toList()
    : const [];

/// Woraus sich die Prognose eines Kontos zusammensetzt: Stand, Einnahmen, feste
/// Zahlungen, Umbuchungen, Alltagsausgaben und der Verlauf bis zum nächsten Gehalt.
class AccountForecastPage extends StatefulWidget {
  const AccountForecastPage({
    required this.controller,
    required this.accountId,
    super.key,
  });

  final MobileConnectionController controller;
  final int accountId;

  @override
  State<AccountForecastPage> createState() => _AccountForecastPageState();
}

class _AccountForecastPageState extends State<AccountForecastPage> {
  Map<String, dynamic>? _data;
  String? _error;
  bool _saving = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final result = await widget.controller.readOnce(
      (api) => api.accountForecast(widget.accountId),
    );
    if (!mounted) return;
    setState(() {
      _data = result.data;
      _error = result.error;
    });
  }

  /// Legt eine Zahlung, die nach Jahresbeitrag aussieht, als jährlichen Vertrag an.
  Future<void> _addYearly(Map<String, dynamic> rare) async {
    final messenger = ScaffoldMessenger.of(context);
    final name = rare['name']?.toString() ?? '';
    final error = await widget.controller.createContract({
      'name': name,
      'amount_cents': -_int(rare['cents']),
      'interval': 'jährlich',
      'next_due': rare['next_due'],
      'match_pattern': name,
      if (rare['account_id'] is int) 'account_id': rare['account_id'],
    });
    if (!mounted) return;
    messenger.showSnackBar(
      SnackBar(
        content: Text(
          error ?? '$name steht jetzt als jährlicher Vertrag in der Prognose.',
        ),
      ),
    );
    await _load();
  }

  Future<void> _setWarn(bool on) async {
    setState(() => _saving = true);
    final error = await widget.controller.updateAccount(widget.accountId, {
      'forecast_warn': on,
    });
    if (!mounted) return;
    setState(() => _saving = false);
    if (error != null) {
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: Text(error)));
      return;
    }
    await _load();
  }

  @override
  Widget build(BuildContext context) {
    final data = _data;
    final account = data?['account'] is Map
        ? Map<String, dynamic>.from(data!['account'] as Map)
        : const <String, dynamic>{};
    return Scaffold(
      appBar: AppBar(title: Text('Prognose ${account['name'] ?? ''}'.trim())),
      body: RefreshIndicator(
        onRefresh: _load,
        child: ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
          children: [
            if (data == null && _error == null)
              const Padding(
                padding: EdgeInsets.only(top: 40),
                child: Center(child: CircularProgressIndicator()),
              )
            else if (data == null)
              QuietMessage(_error!)
            else if (data['ready'] != true)
              QuietMessage(data['reason']?.toString() ?? 'Keine Prognose.')
            else
              ...forecastBreakdown(
                context,
                data,
                onRare: widget.controller.canEditIncomes ? _addYearly : null,
              ),
            if (data != null &&
                data['ready'] == true &&
                widget.controller.canEditOverdraft)
              SwitchListTile(
                contentPadding: EdgeInsets.zero,
                value: data['warn'] != false,
                onChanged: _saving ? null : _setWarn,
                title: const Text('Warnen, wenn es ins Minus rutscht'),
                subtitle: const Text(
                  'Aus für Konten, die du von Hand auffüllst.',
                ),
              ),
            if (widget.controller.canManageTransfers)
              Padding(
                padding: const EdgeInsets.only(top: 8),
                child: OutlinedButton.icon(
                  onPressed: () async {
                    await showTransfersPage(
                      context,
                      controller: widget.controller,
                    );
                    if (mounted) await _load();
                  },
                  icon: const Icon(Icons.swap_horiz),
                  label: const Text('Regelmäßige Umbuchungen'),
                ),
              ),
          ],
        ),
      ),
    );
  }
}

/// Die Aufschlüsselung als Liste von Widgets; eigene Funktion für die Tests.
List<Widget> forecastBreakdown(
  BuildContext context,
  Map<String, dynamic> data, {
  void Function(Map<String, dynamic> rare)? onRare,
}) {
  final textTheme = Theme.of(context).textTheme;
  final klar = KlarColors.of(context);
  final account = Map<String, dynamic>.from(data['account'] as Map);
  final until = data['until']?.toString() ?? '';
  final low = data['low'] is Map
      ? Map<String, dynamic>.from(data['low'] as Map)
      : null;
  final every = data['everyday'] is Map
      ? Map<String, dynamic>.from(data['everyday'] as Map)
      : const <String, dynamic>{};
  final days = _maps(
    data['days'],
  ).where((d) => (d['date']?.toString() ?? '').compareTo(until) <= 0).toList();
  final lowDate = low?['date'];
  final shownDays = [
    for (var i = 0; i < days.length; i++)
      if (_maps(days[i]['payments']).isNotEmpty ||
          days[i]['date'] == lowDate ||
          i == days.length - 1)
        days[i],
  ];

  Widget line(String label, int cents, {String? hint, bool bold = false}) =>
      Padding(
        padding: const EdgeInsets.symmetric(vertical: 4),
        child: Row(
          children: [
            Expanded(
              child: Text(
                hint == null ? label : '$label ($hint)',
                style: bold ? textTheme.titleSmall : textTheme.bodyMedium,
              ),
            ),
            Text(
              cents > 0
                  ? formatSignedEuro(cents / 100)
                  : formatEuro(cents / 100),
              style: (bold ? textTheme.titleSmall : textTheme.bodyMedium)
                  ?.copyWith(color: cents < 0 && bold ? klar.warn : null),
            ),
          ],
        ),
      );

  final months = _maps(every['months']);
  final basis = every['basis'] == 'months' && months.isNotEmpty
      ? 'Mittlerer Monat aus ${months.map((m) => '${m['month']} ${formatEuro(_int(m['cents']) / 100)}').join(', ')}'
      : 'Noch kein voller Monat: Schnitt seit der ersten Buchung';

  return [
    Text(
      'Bis ${until.isEmpty ? '–' : formatShortDate(until)}'
      '${data['period_label'] != null ? ' (${data['period_label']})' : ''}',
      style: textTheme.bodySmall,
    ),
    const SizedBox(height: 10),
    OutlinedPanel(
      child: Column(
        children: [
          line('Kontostand heute', _int(account['balance_cents'])),
          line('Erwartete Einnahmen', _int(data['income_cents'])),
          line('Feste Zahlungen', _int(data['fixed_out_cents'])),
          line('Umbuchungen herein', _int(data['transfers_in_cents'])),
          line('Umbuchungen hinaus', _int(data['transfers_out_cents'])),
          line(
            'Alltagsausgaben',
            _int(data['everyday_cents']),
            hint: data['override_cents'] is int
                ? '${formatEuro(_int(data['override_cents']) / 100)} im Monat, '
                      'von Hand'
                : '${formatEuro(_int(data['daily_rate_cents']) / 100)} am Tag',
          ),
          if (_int(data['daily_saving_cents']) > 0 &&
              data['override_cents'] is! int)
            Align(
              alignment: Alignment.centerLeft,
              child: Text(
                'davon ${formatEuro(_int(data['daily_saving_cents']) / 100)} '
                'am Tag Sparen, Investieren und Raten ohne Vertrag',
                style: textTheme.bodySmall,
              ),
            ),
          const Divider(),
          line('Stand am Ende', _int(data['end_cents']), bold: true),
          if (low != null)
            line(
              'Tiefster Stand am ${formatShortDate(low['date'].toString())}',
              _int(low['cents']),
              bold: true,
            ),
        ],
      ),
    ),
    const SizedBox(height: 18),
    Text('Alltagsausgaben dieses Kontos', style: textTheme.titleMedium),
    const SizedBox(height: 4),
    if (data['topup'] == true)
      Padding(
        padding: const EdgeInsets.only(bottom: 6),
        child: Text(
          'Dieses Konto füllst du von Hand auf, ein regelmäßiger Eingang '
          'fehlt. Deshalb rechnet die Prognose hier nur mit den festen '
          'Zahlungen. Soll doch ein Betrag zählen, trag ihn beim Konto als '
          'Ausgaben im Monat ein.',
          style: textTheme.bodyMedium,
        ),
      ),
    Text(
      every['explain'] is String
          ? 'Alles ohne Verträge, Umbuchungen und große Einzelausgaben. '
                '${every['explain']}'
          : '$basis, ohne Verträge, Umbuchungen und große Einzelausgaben. '
                'Etwa ${formatEuro(_int(every['month_cents']) / 100)} im Monat.',
      style: textTheme.bodySmall,
    ),
    for (final c in _maps(every['categories']))
      line(c['name']?.toString() ?? 'Ohne Kategorie', -_int(c['month_cents'])),
    if (_maps(every['rare']).isNotEmpty) ...[
      const SizedBox(height: 18),
      Text('Vielleicht ein Jahresbeitrag', style: textTheme.titleMedium),
      const SizedBox(height: 4),
      Text(
        'Kam in sechs Monaten nur einmal und zählt deshalb nicht im Alltag. '
        'Als Vertrag steht die Zahlung an ihrem Tag in der Prognose.',
        style: textTheme.bodySmall,
      ),
      for (final r in _maps(every['rare']))
        ListTile(
          contentPadding: EdgeInsets.zero,
          title: Text(r['name']?.toString() ?? ''),
          subtitle: Text(
            '${formatShortDate(r['date'].toString())} · '
            '${formatEuro(_int(r['cents']) / 100)}',
          ),
          trailing: onRare == null
              ? null
              : TextButton(
                  onPressed: () => onRare(r),
                  child: const Text('Als Vertrag'),
                ),
        ),
    ],
    const SizedBox(height: 18),
    Text('Verlauf', style: textTheme.titleMedium),
    const SizedBox(height: 4),
    for (final d in shownDays)
      Padding(
        padding: const EdgeInsets.symmetric(vertical: 4),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            SizedBox(
              width: 52,
              child: Text(
                formatShortDate(d['date'].toString()),
                style: textTheme.bodySmall,
              ),
            ),
            Expanded(
              child: Text(
                _maps(d['payments']).isEmpty
                    ? 'nur Alltag'
                    : _maps(d['payments'])
                          .map(
                            (p) =>
                                '${p['name'] ?? 'Zahlung'} '
                                '${formatSignedEuro(_int(p['amount_cents']) / 100)}',
                          )
                          .join(', '),
                style: textTheme.bodySmall,
              ),
            ),
            Text(
              formatEuro(_int(d['balance_cents']) / 100),
              style: textTheme.bodyMedium?.copyWith(
                color: _int(d['balance_cents']) < 0 ? klar.warn : null,
              ),
            ),
          ],
        ),
      ),
    const SizedBox(height: 12),
    Text(data['note']?.toString() ?? '', style: textTheme.bodySmall),
  ];
}
