import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../core/design/app_theme.dart';
import '../../core/formatting.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/networking/mobile_models.dart';
import '../../core/widgets/klar_widgets.dart';

/// Dispo-Rahmen und Dispozins eines Girokontos.
Future<void> showOverdraftSheet(
  BuildContext context, {
  required MobileConnectionController controller,
  required int accountId,
  int? limitCents,
  int? rateMilli,
  String? limitSource,
}) => showModalBottomSheet<void>(
  context: context,
  isScrollControlled: true,
  showDragHandle: true,
  builder: (context) => Padding(
    padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
    child: OverdraftSheet(
      controller: controller,
      accountId: accountId,
      limitCents: limitCents,
      rateMilli: rateMilli,
      limitSource: limitSource,
    ),
  ),
);

/// Die Suche nach dem Zins schlägt nur vor, gespeichert wird mit „Speichern“.
class OverdraftSheet extends StatefulWidget {
  const OverdraftSheet({
    required this.controller,
    required this.accountId,
    this.limitCents,
    this.rateMilli,
    this.limitSource,
    super.key,
  });

  final MobileConnectionController controller;
  final int accountId;
  final int? limitCents;
  final int? rateMilli;

  /// Woher der Rahmen kommt: bank oder hand. Ältere Server schicken nichts.
  final String? limitSource;

  @override
  State<OverdraftSheet> createState() => _OverdraftSheetState();
}

class _OverdraftSheetState extends State<OverdraftSheet> {
  late final TextEditingController _limit;
  late final TextEditingController _rate;
  final _bank = TextEditingController();
  bool _busy = false;
  String? _error;

  /// Die letzte Antwort der Suche; vor der ersten null.
  Map<String, dynamic>? _found;

  @override
  void initState() {
    super.initState();
    final limit = widget.limitCents;
    final rate = widget.rateMilli;
    _limit = TextEditingController(
      text: limit == null
          ? ''
          : (limit / 100).toStringAsFixed(2).replaceAll('.', ','),
    );
    _rate = TextEditingController(
      text: rate == null ? '' : formatPercentMilli(rate),
    );
  }

  @override
  void dispose() {
    _limit.dispose();
    _rate.dispose();
    _bank.dispose();
    super.dispose();
  }

  String get _origin => switch (widget.limitSource) {
    'bank' => 'Kommt vom Bankabruf.',
    'hand' =>
      'Von Hand eingetragen. Leeren, dann gilt beim nächsten Abruf wieder '
          'der Wert der Bank, falls sie einen liefert.',
    _ =>
      'Manche Banken liefern den Rahmen beim Abruf mit, sonst steht er im '
          'Kontoauszug.',
  };

  /// Beim ersten Mal kennt nur der Server die Bank des Kontos.
  Future<void> _search() async {
    final bank = _bank.text.trim();
    setState(() {
      _busy = true;
      _error = null;
    });
    final result = await widget.controller.request(
      'GET',
      '/api/v1/accounts/${widget.accountId}/overdraft-rate',
      query: bank.isEmpty ? null : {'bank': bank},
    );
    if (!mounted) return;
    setState(() {
      _busy = false;
      _error = result.error;
      final data = result.data;
      if (data == null) return;
      _found = data;
      final answered = data['bank'];
      if (bank.isEmpty && answered is String) _bank.text = answered;
    });
  }

  Future<void> _save() async {
    final limitText = _limit.text.trim();
    final limit = limitText.isEmpty || limitText == '0'
        ? 0
        : parseAmountToCents(limitText);
    if (limit == null) {
      setState(() => _error = 'Bitte gib den Dispo-Rahmen als Betrag ein.');
      return;
    }
    final rateText = _rate.text.replaceAll('%', '').trim();
    final percent = double.tryParse(rateText.replaceAll(',', '.'));
    if (rateText.isNotEmpty &&
        (percent == null || !(percent >= 0 && percent <= 30))) {
      setState(() => _error = 'Der Dispozins muss zwischen 0 und 30 liegen.');
      return;
    }
    final rate = percent == null ? null : (percent * 1000).round();
    final changes = <String, dynamic>{
      if (limit != (widget.limitCents ?? 0))
        'overdraft_cents': limit == 0 ? null : limit,
      if (rate != widget.rateMilli) 'overdraft_rate_milli': rate,
    };
    final navigator = Navigator.of(context);
    if (changes.isEmpty) {
      navigator.pop();
      return;
    }
    final messenger = ScaffoldMessenger.maybeOf(context);
    setState(() {
      _busy = true;
      _error = null;
    });
    final error = await widget.controller.updateAccount(
      widget.accountId,
      changes,
    );
    if (!mounted) return;
    if (error != null) {
      setState(() {
        _busy = false;
        _error = error;
      });
      return;
    }
    navigator.pop();
    messenger?.showSnackBar(const SnackBar(content: Text('Dispo gespeichert')));
  }

  List<Map<String, dynamic>> _items(String key) => switch (_found?[key]) {
    final List<dynamic> items =>
      items.whereType<Map<String, dynamic>>().toList(),
    _ => const [],
  };

  /// Adressen kommen von fremden Seiten: nur https, und im Browser statt hier.
  Widget _link(Object? address, String label) {
    final uri = address is String ? Uri.tryParse(address) : null;
    final safe = uri != null && uri.scheme == 'https' && uri.host.isNotEmpty;
    return TextButton(
      onPressed: safe
          ? () => launchUrl(uri, mode: LaunchMode.externalApplication)
          : null,
      child: Text(label),
    );
  }

  Widget _suggestion(Map<String, dynamic> item, TextTheme textTheme) {
    final milli = item['rate_milli'];
    if (milli is! int) return const SizedBox.shrink();
    final rate = formatPercentMilli(milli);
    return Padding(
      padding: const EdgeInsets.only(top: 12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('$rate %', style: textTheme.titleMedium),
          Text('„${item['quote'] ?? ''}“', style: textTheme.bodySmall),
          Text(
            'Gefunden am ${formatShortDate('${item['checked_on'] ?? ''}')}',
            style: textTheme.bodySmall,
          ),
          Wrap(
            children: [
              TextButton(
                onPressed: _busy
                    ? null
                    : () => setState(() => _rate.text = rate),
                child: const Text('Übernehmen'),
              ),
              _link(item['url'], '${item['domain'] ?? 'Quelle'}'),
            ],
          ),
        ],
      ),
    );
  }

  List<Widget> _searchPart(TextTheme textTheme) {
    final suggestions = _items('suggestions');
    final notice = _found?['notice'];
    return [
      const SizedBox(height: 12),
      if (_found != null)
        TextField(
          controller: _bank,
          enabled: !_busy,
          maxLength: 80,
          decoration: const InputDecoration(labelText: 'Bank'),
        ),
      OutlinedButton(
        onPressed: _busy ? null : _search,
        child: const Text('Zinssatz suchen'),
      ),
      const SizedBox(height: 4),
      Text('Gesucht wird nur nach dem Banknamen.', style: textTheme.bodySmall),
      for (final item in suggestions) _suggestion(item, textTheme),
      if (notice is String && notice.isNotEmpty) ...[
        const SizedBox(height: 8),
        Text(notice, style: textTheme.bodySmall),
      ],
      if (_found != null && suggestions.isEmpty) ...[
        for (final item in _items('links'))
          _link(item['url'], '${item['title'] ?? item['domain'] ?? 'Seite'}'),
        if (_found?['search_url'] != null)
          _link(_found?['search_url'], 'Selbst suchen'),
      ],
    ];
  }

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    const number = TextInputType.numberWithOptions(decimal: true);
    return SafeArea(
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text('Dispo', style: textTheme.titleLarge),
            const SizedBox(height: 14),
            TextField(
              controller: _limit,
              enabled: !_busy,
              keyboardType: number,
              decoration: const InputDecoration(
                labelText: 'Dispo-Rahmen (leer: keiner)',
                suffixText: '€',
              ),
            ),
            const SizedBox(height: 4),
            Text(_origin, style: textTheme.bodySmall),
            const SizedBox(height: 12),
            TextField(
              controller: _rate,
              enabled: !_busy,
              keyboardType: number,
              decoration: const InputDecoration(
                labelText: 'Dispozins pro Jahr',
                suffixText: '%',
              ),
            ),
            if (widget.controller.canSearchOverdraftRate)
              ..._searchPart(textTheme),
            if (_error != null) ...[
              const SizedBox(height: 10),
              Text(
                _error!,
                style: TextStyle(color: KlarColors.of(context).warn),
              ),
            ],
            const SizedBox(height: 16),
            SizedBox(
              width: double.infinity,
              child: FilledButton(
                onPressed: _busy ? null : _save,
                child: Text(_busy ? 'Einen Moment …' : 'Speichern'),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
