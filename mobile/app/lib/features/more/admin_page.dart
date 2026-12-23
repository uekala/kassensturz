import 'package:file_picker/file_picker.dart';
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/formatting.dart';
import '../../core/networking/mobile_connection_controller.dart';
import '../../core/networking/mobile_models.dart';
import '../../core/widgets/klar_widgets.dart';
import '../accounts/konten_import_page.dart';

// Verwaltung wie in der Weboberfläche unter „Einstellungen“: Angaben, Puffer, Monat,
// Personen und ihre Budgets, ähnliche Empfänger, Zahlungskalender, Geräte und Daten.
// Bank-PIN, Bankzugänge, die PIN-Sperre des Webs, neues Handy koppeln und das
// Herunterladen der ganzen Datenbank bleiben bewusst im Web.

int _int(dynamic value) => value is int ? value : 0;
String _text(dynamic value) => value == null ? '' : value.toString();
List<Map<String, dynamic>> _list(dynamic value) => value is List
    ? value.whereType<Map>().map(Map<String, dynamic>.from).toList()
    : const [];
String _euro(int cents) => formatEuro(cents / 100);
String _inputEuro(int cents) =>
    cents == 0 ? '' : (cents / 100).toStringAsFixed(2).replaceAll('.', ',');

void _toast(BuildContext context, String text) {
  ScaffoldMessenger.of(context)
    ..hideCurrentSnackBar()
    ..showSnackBar(SnackBar(content: Text(text)));
}

Future<bool> _confirm(BuildContext context, String title, String body) async {
  final answer = await showDialog<bool>(
    context: context,
    builder: (context) => AlertDialog(
      title: Text(title),
      content: Text(body),
      actions: [
        TextButton(
          onPressed: () => Navigator.of(context).pop(false),
          child: const Text('Abbrechen'),
        ),
        FilledButton(
          onPressed: () => Navigator.of(context).pop(true),
          child: const Text('Ja'),
        ),
      ],
    ),
  );
  return answer ?? false;
}

/// Kachelseite „Verwaltung“ unter „Mehr“.
class AdminPage extends StatelessWidget {
  const AdminPage({required this.controller, super.key});

  final MobileConnectionController controller;

  void _open(BuildContext context, Widget page) =>
      Navigator.of(context).push<void>(MaterialPageRoute(builder: (_) => page));

  @override
  Widget build(BuildContext context) {
    final c = controller;
    return Scaffold(
      appBar: AppBar(title: const Text('Verwaltung')),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
        children: [
          Text(
            'Alles, was du sonst in der Weboberfläche unter „Einstellungen“ '
            'erledigst. Bank-PIN und FinTS-Zugänge, der Open-Banking-'
            'Schlüssel, die PIN-Sperre des Webs, ein neues Handy koppeln und '
            'die komplette Sicherung bleiben aus Sicherheitsgründen in der '
            'Weboberfläche.',
            style: Theme.of(context).textTheme.bodySmall,
          ),
          const SizedBox(height: 16),
          TileGrid(
            children: [
              if (c.canEditSettings)
                KlarTile(
                  icon: Icons.person_outline_rounded,
                  title: 'Du & Monat',
                  subtitle: 'Angaben für Kündigungen, Puffer, Monat',
                  onTap: () =>
                      _open(context, ProfileSettingsPage(controller: c)),
                ),
              if (c.canManagePersons)
                KlarTile(
                  icon: Icons.family_restroom_rounded,
                  title: 'Personen',
                  subtitle: 'Wer mitmacht, eigene Budgets',
                  onTap: () => _open(context, PersonsPage(controller: c)),
                ),
              if (c.canEditSettings && c.canGroupPayees)
                KlarTile(
                  icon: Icons.merge_type_rounded,
                  title: 'Ähnliche Empfänger',
                  subtitle: 'Zusammenfassen und trennen',
                  onTap: () => _open(context, PayeeGroupsPage(controller: c)),
                ),
              if (c.canManageCalendar)
                KlarTile(
                  icon: Icons.event_outlined,
                  title: 'Zahlungskalender',
                  subtitle: 'Für Home Assistant',
                  onTap: () => _open(context, CalendarPage(controller: c)),
                ),
              if (c.canManageDevices)
                KlarTile(
                  icon: Icons.phone_android_rounded,
                  title: 'Geräte',
                  subtitle: 'Gekoppelte Handys',
                  onTap: () => _open(context, DevicesPage(controller: c)),
                ),
              if (c.canManageImports)
                KlarTile(
                  icon: Icons.account_balance_rounded,
                  title: 'Konten & Import',
                  subtitle: 'Banken, Finanzguru-Abgleich, Dateien',
                  onTap: () => _open(context, KontenImportPage(controller: c)),
                ),
              if (c.canExport || c.canCheckBackups)
                KlarTile(
                  icon: Icons.storage_rounded,
                  title: 'Daten',
                  subtitle: 'CSV, Sicherung prüfen',
                  onTap: () => _open(context, DataPage(controller: c)),
                ),
            ],
          ),
        ],
      ),
    );
  }
}

/// Angaben für Kündigungen, Sicherheitspuffer, Rücklage und Monatsart.
class ProfileSettingsPage extends StatefulWidget {
  const ProfileSettingsPage({required this.controller, super.key});

  final MobileConnectionController controller;

  @override
  State<ProfileSettingsPage> createState() => _ProfileSettingsPageState();
}

class _ProfileSettingsPageState extends State<ProfileSettingsPage> {
  final _name = TextEditingController();
  final _street = TextEditingController();
  final _city = TextEditingController();
  final _email = TextEditingController();
  final _buffer = TextEditingController();
  bool _reserve = false;
  bool _stable = true;
  bool _hasStable = false;
  String _basis = 'auto';
  String _current = 'calendar';
  bool _loaded = false;
  bool _saving = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    for (final c in [_name, _street, _city, _email, _buffer]) {
      c.dispose();
    }
    super.dispose();
  }

  void _apply(Map<String, dynamic> data) {
    final profile = data['profile'] is Map
        ? Map<String, dynamic>.from(data['profile'] as Map)
        : <String, dynamic>{};
    _name.text = _text(profile['name']);
    _street.text = _text(profile['street']);
    _city.text = _text(profile['city']);
    _email.text = _text(profile['email']);
    _buffer.text = _inputEuro(_int(data['buffer_cents']));
    _reserve = data['deduct_reserve'] == true;
    // Ältere Server kennen die Einstellung nicht: dann kein Schalter und nichts senden.
    _hasStable = data.containsKey('budget_income_mode');
    _stable = data['budget_income_mode'] != 'periode';
    _basis = _text(data['month_basis_choice']).isEmpty
        ? 'auto'
        : _text(data['month_basis_choice']);
    _current = _text(data['month_basis']);
  }

  Future<void> _load() async {
    final result = await widget.controller.request('GET', '/api/v1/settings');
    if (!mounted) return;
    setState(() {
      _loaded = true;
      _error = result.error;
      if (result.data != null) _apply(result.data!);
    });
  }

  Future<void> _save() async {
    final buffer = _buffer.text.trim().isEmpty
        ? 0
        : parseAmountToCents(_buffer.text);
    if (buffer == null || buffer < 0) {
      _toast(context, 'Bitte einen gültigen Puffer eintragen.');
      return;
    }
    setState(() => _saving = true);
    final result = await widget.controller.request(
      'PUT',
      '/api/v1/settings',
      body: {
        'profile': {
          'name': _name.text.trim(),
          'street': _street.text.trim(),
          'city': _city.text.trim(),
          'email': _email.text.trim(),
        },
        'buffer_cents': buffer,
        'deduct_reserve': _reserve,
        'month_basis': _basis,
        if (_hasStable) 'budget_income_mode': _stable ? 'stabil' : 'periode',
      },
      reload: true,
    );
    if (!mounted) return;
    setState(() {
      _saving = false;
      if (result.data != null) _apply(result.data!);
    });
    _toast(context, result.error ?? 'Gespeichert');
  }

  Widget _field(TextEditingController c, String label, {TextInputType? type}) =>
      Padding(
        padding: const EdgeInsets.only(bottom: 10),
        child: TextField(
          controller: c,
          keyboardType: type,
          decoration: InputDecoration(labelText: label),
        ),
      );

  @override
  Widget build(BuildContext context) {
    final small = Theme.of(context).textTheme.bodySmall;
    Widget basis(String value, String title, String detail) =>
        RadioListTile<String>(
          contentPadding: EdgeInsets.zero,
          value: value,
          title: Text(title),
          subtitle: Text(detail, style: small),
        );
    return Scaffold(
      appBar: AppBar(title: const Text('Du & Monat')),
      body: !_loaded
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
              children: [
                if (_error != null) QuietMessage(_error!),
                const SectionTitle('Deine Angaben für Kündigungen'),
                const SizedBox(height: 8),
                _field(_name, 'Vor- und Nachname'),
                _field(_street, 'Straße und Hausnummer'),
                _field(_city, 'PLZ und Ort'),
                _field(_email, 'E-Mail', type: TextInputType.emailAddress),
                const SizedBox(height: 14),
                const SectionTitle('Sicherheitspuffer'),
                const SizedBox(height: 8),
                _field(
                  _buffer,
                  'So viel soll bei „frei verfügbar“ immer übrig bleiben',
                  type: const TextInputType.numberWithOptions(decimal: true),
                ),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  value: _reserve,
                  onChanged: (v) => setState(() => _reserve = v),
                  title: const Text('Rücklage für seltene Kosten abziehen'),
                  subtitle: Text(
                    'Viertel-, halb- und jährliche Kosten von „frei verfügbar“ '
                    'abziehen. Aus lassen, wenn du dafür schon auf einem '
                    'Sparkonto zurücklegst.',
                    style: small,
                  ),
                ),
                if (_hasStable) ...[
                  const SizedBox(height: 14),
                  const SectionTitle('Budgets'),
                  SwitchListTile(
                    contentPadding: EdgeInsets.zero,
                    value: _stable,
                    onChanged: (v) => setState(() => _stable = v),
                    title: const Text('Budgets nach regelmäßigem Einkommen'),
                    subtitle: Text(
                      'Prozent-Budgets und Notgroschen rechnen mit dem festen '
                      'Betrag der Einkommensregel, sonst mit dem üblichen '
                      'Eingang der letzten sechs Perioden. Weihnachtsgeld oder '
                      'eine Prämie verschieben die Budgets dann nicht. Aus: Es '
                      'zählt, was in der Periode eingegangen ist.',
                      style: small,
                    ),
                  ),
                ],
                const SizedBox(height: 14),
                const SectionTitle('Monat rechnen nach'),
                RadioGroup<String>(
                  groupValue: _basis,
                  onChanged: (v) => setState(() => _basis = v ?? _basis),
                  child: Column(
                    children: [
                      basis(
                        'auto',
                        'Automatisch',
                        'Gehaltsmonat, sobald ein Gehalt bekannt ist, sonst '
                            'Kalendermonat. Gerade: '
                            '${_current == 'salary' ? 'Gehaltsmonat' : 'Kalendermonat'}.',
                      ),
                      basis(
                        'calendar',
                        'Kalendermonat',
                        'Vom 1. bis zum Monatsletzten.',
                      ),
                      basis(
                        'salary',
                        'Gehaltsmonat',
                        'Von Gehaltseingang zu Gehaltseingang.',
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 16),
                FilledButton(
                  onPressed: _saving ? null : _save,
                  child: Text(_saving ? 'Speichert …' : 'Speichern'),
                ),
              ],
            ),
    );
  }
}

/// Personen des Haushalts: anlegen, ändern, entfernen und eigene Budgets.
class PersonsPage extends StatefulWidget {
  const PersonsPage({required this.controller, super.key});

  final MobileConnectionController controller;

  @override
  State<PersonsPage> createState() => _PersonsPageState();
}

class _PersonsPageState extends State<PersonsPage> {
  List<Map<String, dynamic>> _persons = const [];
  int? _me;
  bool _loaded = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final result = await widget.controller.request('GET', '/api/v1/persons');
    if (!mounted) return;
    setState(() {
      _loaded = true;
      _error = result.error;
      _persons = _list(result.data?['items']);
      final me = result.data?['me'];
      _me = me is int ? me : null;
    });
  }

  Future<void> _edit([Map<String, dynamic>? person]) async {
    final name = TextEditingController(text: _text(person?['name']));
    final weight = TextEditingController(
      text: person == null ? '1' : _text(person['share_weight']),
    );
    var child = person?['is_child'] == true;
    final isMe = person != null && person['id'] == _me;
    final action = await showModalBottomSheet<String>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (context) => StatefulBuilder(
        builder: (context, setSheet) => Padding(
          padding: EdgeInsets.fromLTRB(
            20,
            0,
            20,
            20 + MediaQuery.of(context).viewInsets.bottom,
          ),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(
                person == null ? 'Person hinzufügen' : 'Person bearbeiten',
                style: Theme.of(context).textTheme.titleLarge,
              ),
              const SizedBox(height: 12),
              TextField(
                controller: name,
                autofocus: person == null,
                decoration: const InputDecoration(labelText: 'Name'),
              ),
              const SizedBox(height: 10),
              TextField(
                controller: weight,
                keyboardType: TextInputType.number,
                decoration: const InputDecoration(
                  labelText: 'Anteil an geteilten Ausgaben',
                  helperText: '1 = gleicher Teil, 0 = trägt nichts',
                ),
              ),
              SwitchListTile(
                contentPadding: EdgeInsets.zero,
                value: child,
                onChanged: isMe ? null : (v) => setSheet(() => child = v),
                title: const Text('Kind'),
                subtitle: Text(
                  isMe
                      ? 'Dieses Handy gehört zu dieser Person.'
                      : 'Ein Kinderhandy sieht nur eigene Konten und ändert nichts.',
                ),
              ),
              const SizedBox(height: 10),
              FilledButton(
                onPressed: () => Navigator.of(context).pop('save'),
                child: Text(person == null ? 'Anlegen' : 'Speichern'),
              ),
              if (person != null) ...[
                const SizedBox(height: 6),
                TextButton(
                  onPressed: () => Navigator.of(context).pop('budgets'),
                  child: const Text('Eigene Budgets'),
                ),
                TextButton(
                  onPressed: () => Navigator.of(context).pop('delete'),
                  child: const Text('Person entfernen'),
                ),
              ],
            ],
          ),
        ),
      ),
    );
    if (!mounted || action == null) return;
    if (action == 'budgets' && person != null) {
      await Navigator.of(context).push<void>(
        MaterialPageRoute(
          builder: (_) => PersonBudgetsPage(
            controller: widget.controller,
            personId: _int(person['id']),
            name: _text(person['name']),
          ),
        ),
      );
      return;
    }
    if (action == 'delete' && person != null) {
      if (!await _confirm(
        context,
        'Person entfernen?',
        '${_text(person['name'])} wird aus dem Haushalt entfernt. Konten, '
            'Sparziele und Handys der Person musst du vorher im Web neu zuordnen.',
      )) {
        return;
      }
      final result = await widget.controller.request(
        'DELETE',
        '/api/v1/persons/${person['id']}',
        reload: true,
      );
      if (!mounted) return;
      _toast(context, result.error ?? 'Entfernt');
      await _load();
      return;
    }
    final share = int.tryParse(weight.text.trim());
    final body = <String, dynamic>{
      'name': name.text.trim(),
      if (!isMe) 'is_child': child,
      'share_weight': ?share,
    };
    final result = person == null
        ? await widget.controller.request(
            'POST',
            '/api/v1/persons',
            body: body,
            reload: true,
          )
        : await widget.controller.request(
            'PATCH',
            '/api/v1/persons/${person['id']}',
            body: body,
            reload: true,
          );
    if (!mounted) return;
    _toast(context, result.error ?? 'Gespeichert');
    await _load();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Personen')),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: () => _edit(),
        icon: const Icon(Icons.person_add_alt_rounded),
        label: const Text('Person hinzufügen'),
      ),
      body: RefreshIndicator(
        onRefresh: _load,
        child: ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: const EdgeInsets.fromLTRB(20, 8, 20, 96),
          children: [
            Text(
              'Für Paare und Familien: Jede Person sieht in der App ihre '
              'eigenen Konten und die gemeinsamen. Konten und Handys ordnest '
              'du in der Weboberfläche zu.',
              style: Theme.of(context).textTheme.bodySmall,
            ),
            const SizedBox(height: 12),
            if (!_loaded)
              const Center(child: CircularProgressIndicator())
            else if (_persons.isEmpty)
              QuietMessage(
                _error ??
                    'Noch niemand angelegt. Solange kein Konto einer Person '
                        'gehört, sieht jedes gekoppelte Handy alles.',
              )
            else
              for (final p in _persons)
                EntryRow(
                  title: _text(p['name']),
                  detail: [
                    _int(p['accounts']) == 1
                        ? '1 eigenes Konto'
                        : '${_int(p['accounts'])} eigene Konten',
                    _int(p['devices']) == 1
                        ? '1 Handy'
                        : '${_int(p['devices'])} Handys',
                    if (_persons.length > 1)
                      'Anteil ${_int(p['share_weight'])}',
                  ].join(' · '),
                  amount: p['id'] == _me ? 'du' : '',
                  badge: p['is_child'] == true ? 'Kind' : null,
                  onTap: () => _edit(p),
                ),
          ],
        ),
      ),
    );
  }
}

/// Eigene Budgets einer Person: zählen nur die Ausgaben von ihren eigenen Konten.
class PersonBudgetsPage extends StatefulWidget {
  const PersonBudgetsPage({
    required this.controller,
    required this.personId,
    required this.name,
    super.key,
  });

  final MobileConnectionController controller;
  final int personId;
  final String name;

  @override
  State<PersonBudgetsPage> createState() => _PersonBudgetsPageState();
}

class _PersonBudgetsPageState extends State<PersonBudgetsPage> {
  Map<int, int> _limits = const {};
  Map<int, int> _spent = const {};
  bool _loaded = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final result = await widget.controller.request(
      'GET',
      '/api/v1/persons/${widget.personId}/budgets',
    );
    if (!mounted) return;
    setState(() {
      _loaded = true;
      _error = result.error;
      _limits = {
        for (final l in _list(result.data?['limits']))
          _int(l['category_id']): _int(l['cents']),
      };
      _spent = {
        for (final b in _list(result.data?['items']))
          _int(b['category_id']): _int(b['spent_cents']),
      };
    });
  }

  Future<void> _edit(ServerCategory category) async {
    final input = TextEditingController(
      text: _inputEuro(_limits[category.id] ?? 0),
    );
    final value = await showDialog<String>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(category.name),
        content: TextField(
          controller: input,
          autofocus: true,
          keyboardType: const TextInputType.numberWithOptions(decimal: true),
          decoration: const InputDecoration(
            labelText: 'Budget im Monat',
            helperText: 'Leer lassen entfernt das Budget',
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(),
            child: const Text('Abbrechen'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(context).pop(input.text),
            child: const Text('Speichern'),
          ),
        ],
      ),
    );
    if (value == null || !mounted) return;
    final cents = value.trim().isEmpty ? null : parseAmountToCents(value);
    if (value.trim().isNotEmpty && (cents == null || cents <= 0)) {
      _toast(context, 'Bitte einen gültigen Betrag eintragen.');
      return;
    }
    final result = await widget.controller.request(
      'PUT',
      '/api/v1/persons/${widget.personId}/budgets/${category.id}',
      body: {'budget_cents': cents},
    );
    if (!mounted) return;
    _toast(context, result.error ?? 'Gespeichert');
    await _load();
  }

  @override
  Widget build(BuildContext context) {
    final expense = widget.controller.categories
        .where((c) => c.kind == 'expense')
        .toList();
    final withBudget = expense.where((c) => _limits.containsKey(c.id));
    final without = expense.where((c) => !_limits.containsKey(c.id));
    return Scaffold(
      appBar: AppBar(title: Text('Budgets von ${widget.name}')),
      body: !_loaded
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
              children: [
                if (_error != null) QuietMessage(_error!),
                Text(
                  'Zählt nur Ausgaben von den eigenen Konten dieser Person.',
                  style: Theme.of(context).textTheme.bodySmall,
                ),
                const SizedBox(height: 8),
                for (final c in withBudget)
                  EntryRow(
                    title: c.name,
                    detail: 'bisher ${_euro(_spent[c.id] ?? 0)} ausgegeben',
                    amount: _euro(_limits[c.id] ?? 0),
                    onTap: () => _edit(c),
                  ),
                const SizedBox(height: 14),
                const SectionTitle('Budget hinzufügen'),
                for (final c in without)
                  ListTile(
                    contentPadding: EdgeInsets.zero,
                    title: Text(c.name),
                    trailing: const Icon(Icons.add_rounded),
                    onTap: () => _edit(c),
                  ),
              ],
            ),
    );
  }
}

/// Ähnliche Empfänger: Schwelle, Gruppen mit Schreibweisen, getrennte Namen.
class PayeeGroupsPage extends StatefulWidget {
  const PayeeGroupsPage({required this.controller, super.key});

  final MobileConnectionController controller;

  @override
  State<PayeeGroupsPage> createState() => _PayeeGroupsPageState();
}

class _PayeeGroupsPageState extends State<PayeeGroupsPage> {
  Map<String, dynamic>? _data;
  double _similarity = 90;
  String? _error;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final result = await widget.controller.request(
      'GET',
      '/api/v1/payees/groups',
    );
    if (!mounted) return;
    setState(() {
      _error = result.error;
      _data = result.data ?? _data ?? const {};
      _similarity = _int(_data!['similarity']).toDouble();
    });
  }

  Future<void> _setSimilarity(int value) async {
    setState(() => _busy = true);
    final result = await widget.controller.request(
      'PUT',
      '/api/v1/settings',
      body: {'payee_similarity': value},
      reload: true,
    );
    if (!mounted) return;
    setState(() => _busy = false);
    _toast(context, result.error ?? 'Gespeichert');
    await _load();
  }

  Future<void> _separate(String name, bool separate) async {
    setState(() => _busy = true);
    final result = await widget.controller.request(
      'POST',
      '/api/v1/payee/separate',
      body: {'name': name, 'separate': separate},
      reload: true,
    );
    if (!mounted) return;
    setState(() => _busy = false);
    _toast(
      context,
      result.error ??
          (separate ? '$name getrennt' : '$name wieder zusammengefasst'),
    );
    await _load();
  }

  @override
  Widget build(BuildContext context) {
    final data = _data;
    final textTheme = Theme.of(context).textTheme;
    final off = _similarity < 80;
    return Scaffold(
      appBar: AppBar(title: const Text('Ähnliche Empfänger')),
      body: data == null
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
              children: [
                if (_error != null) QuietMessage(_error!),
                Text(
                  off
                      ? 'Aus: Jede Schreibweise zählt als eigener Empfänger.'
                      : 'Namen ab ${_similarity.round()} % Ähnlichkeit gelten als '
                            'derselbe Empfänger.',
                  style: textTheme.bodyMedium,
                ),
                Slider(
                  value: off ? 75 : _similarity.clamp(80, 100),
                  min: 75,
                  max: 100,
                  divisions: 25,
                  label: off ? 'aus' : '${_similarity.round()} %',
                  onChanged: _busy
                      ? null
                      : (v) => setState(() => _similarity = v < 80 ? 0 : v),
                  onChangeEnd: _busy
                      ? null
                      : (v) => _setSimilarity(v < 80 ? 0 : v.round()),
                ),
                const SizedBox(height: 8),
                SectionTitle('Zusammengefasst (${_int(data['group_count'])})'),
                for (final g in _list(data['groups']))
                  OutlinedPanel(
                    padding: const EdgeInsets.fromLTRB(14, 10, 8, 6),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(_text(g['name']), style: textTheme.titleMedium),
                        for (final v in _list(g['variants']))
                          Row(
                            children: [
                              Expanded(
                                child: Text(
                                  '${_text(v['name'])} (${_int(v['count'])})',
                                  style: textTheme.bodySmall,
                                ),
                              ),
                              TextButton(
                                onPressed: _busy
                                    ? null
                                    : () => _separate(_text(v['name']), true),
                                child: const Text('trennen'),
                              ),
                            ],
                          ),
                      ],
                    ),
                  ),
                if (_list(data['separate']).isNotEmpty) ...[
                  const SizedBox(height: 14),
                  const SectionTitle('Getrennt'),
                  for (final s in _list(data['separate']))
                    ListTile(
                      contentPadding: EdgeInsets.zero,
                      title: Text(_text(s['name'])),
                      trailing: TextButton(
                        onPressed: _busy
                            ? null
                            : () => _separate(_text(s['name']), false),
                        child: const Text('Wieder zusammenfassen'),
                      ),
                    ),
                ],
              ],
            ),
    );
  }
}

/// Zahlungskalender für Home Assistant: Adresse erstellen, erneuern, ausschalten.
class CalendarPage extends StatefulWidget {
  const CalendarPage({required this.controller, super.key});

  final MobileConnectionController controller;

  @override
  State<CalendarPage> createState() => _CalendarPageState();
}

class _CalendarPageState extends State<CalendarPage> {
  Map<String, dynamic>? _data;
  String? _error;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _run('GET');
  }

  Future<void> _run(String method, [String? action, String? done]) async {
    if (action == 'renew' &&
        !await _confirm(
          context,
          'Neue Adresse?',
          'Die bisherige Adresse gilt dann nicht mehr. Du musst sie in Home '
              'Assistant ersetzen.',
        )) {
      return;
    }
    setState(() => _busy = true);
    final result = await widget.controller.request(
      method,
      '/api/v1/calendar',
      body: action == null ? null : {'action': action},
    );
    if (!mounted) return;
    setState(() {
      _busy = false;
      _error = result.error;
      _data = result.data ?? _data ?? const {};
    });
    if (done != null) _toast(context, result.error ?? done);
  }

  @override
  Widget build(BuildContext context) {
    final data = _data;
    final small = Theme.of(context).textTheme.bodySmall;
    final enabled = data?['enabled'] == true;
    return Scaffold(
      appBar: AppBar(title: const Text('Zahlungskalender')),
      body: data == null
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
              children: [
                if (_error != null) QuietMessage(_error!),
                Text(
                  'Kommende Abbuchungen, Eingänge, geplante Ausgaben und letzte '
                  'Tage zum Kündigen als Kalender in Home Assistant, ein Jahr im '
                  'Voraus.',
                  style: small,
                ),
                const SizedBox(height: 14),
                if (!enabled)
                  FilledButton(
                    onPressed: _busy
                        ? null
                        : () => _run('POST', 'on', 'Kalender eingeschaltet'),
                    child: const Text('Kalender-Adresse erstellen'),
                  )
                else ...[
                  Text(
                    'In Home Assistant unter Einstellungen → Geräte & Dienste → '
                    'Integration hinzufügen → Remote Calendar eintragen:',
                    style: small,
                  ),
                  const SizedBox(height: 6),
                  SelectableText(_text(data['url'])),
                  const SizedBox(height: 6),
                  Text(
                    'Erreichbar nur im internen Netz des Servers. Wer die '
                    'Adresse kennt, sieht die Termine mit Beträgen.',
                    style: small,
                  ),
                  const SizedBox(height: 12),
                  Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: [
                      OutlinedButton(
                        onPressed: () async {
                          await Clipboard.setData(
                            ClipboardData(text: _text(data['url'])),
                          );
                          if (context.mounted) _toast(context, 'Kopiert');
                        },
                        child: const Text('Adresse kopieren'),
                      ),
                      OutlinedButton(
                        onPressed: _busy
                            ? null
                            : () => _run(
                                'POST',
                                'renew',
                                'Neue Adresse erstellt',
                              ),
                        child: const Text('Neue Adresse'),
                      ),
                      OutlinedButton(
                        onPressed: _busy
                            ? null
                            : () =>
                                  _run('POST', 'off', 'Kalender ausgeschaltet'),
                        child: const Text('Ausschalten'),
                      ),
                    ],
                  ),
                  const SizedBox(height: 16),
                  SectionTitle('Als Nächstes (${_int(data['count'])} im Jahr)'),
                  for (final e in _list(data['next']))
                    ListTile(
                      contentPadding: EdgeInsets.zero,
                      title: Text(_text(e['summary'])),
                      subtitle: Text(formatShortDate(_text(e['date']))),
                    ),
                ],
              ],
            ),
    );
  }
}

/// Gekoppelte Geräte ansehen und andere abmelden.
class DevicesPage extends StatefulWidget {
  const DevicesPage({required this.controller, super.key});

  final MobileConnectionController controller;

  @override
  State<DevicesPage> createState() => _DevicesPageState();
}

class _DevicesPageState extends State<DevicesPage> {
  List<Map<String, dynamic>> _items = const [];
  bool _loaded = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final result = await widget.controller.request('GET', '/api/v1/devices');
    if (!mounted) return;
    setState(() {
      _loaded = true;
      _error = result.error;
      _items = _list(result.data?['items']);
    });
  }

  Future<void> _revoke(Map<String, dynamic> device) async {
    if (!await _confirm(
      context,
      '${_text(device['name'])} abmelden?',
      'Das Gerät kommt nicht mehr an deine Daten. Zum erneuten Koppeln '
          'brauchst du einen neuen QR-Code aus der Weboberfläche.',
    )) {
      return;
    }
    final result = await widget.controller.request(
      'DELETE',
      '/api/v1/devices/${Uri.encodeComponent(_text(device['id']))}',
    );
    if (!mounted) return;
    _toast(context, result.error ?? 'Abgemeldet');
    await _load();
  }

  @override
  Widget build(BuildContext context) {
    final active = _items.where((d) => d['revoked_at'] == null).toList();
    return Scaffold(
      appBar: AppBar(title: const Text('Geräte')),
      body: RefreshIndicator(
        onRefresh: _load,
        child: ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
          children: [
            Text(
              'Ein neues Handy koppelst du mit dem QR-Code in der Weboberfläche, '
              'dort ordnest du es auch einer Person zu.',
              style: Theme.of(context).textTheme.bodySmall,
            ),
            const SizedBox(height: 10),
            if (!_loaded)
              const Center(child: CircularProgressIndicator())
            else if (active.isEmpty)
              QuietMessage(_error ?? 'Keine Geräte gekoppelt.')
            else
              for (final d in active)
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  leading: const Icon(Icons.phone_android_rounded),
                  title: Text(_text(d['name'])),
                  subtitle: Text(
                    d['this_device'] == true
                        ? 'Dieses Handy'
                        : 'Zuletzt ${formatShortDate(_text(d['last_used_at'] ?? d['created_at']))}',
                  ),
                  trailing: d['this_device'] == true
                      ? null
                      : TextButton(
                          onPressed: () => _revoke(d),
                          child: const Text('Abmelden'),
                        ),
                ),
          ],
        ),
      ),
    );
  }
}

/// Daten: Export als CSV, Zustand der Datenbank, Sicherung prüfen, Wiederherstellung proben.
class DataPage extends StatefulWidget {
  const DataPage({required this.controller, super.key});

  final MobileConnectionController controller;

  @override
  State<DataPage> createState() => _DataPageState();
}

class _DataPageState extends State<DataPage> {
  Map<String, dynamic>? _health;
  String? _result;
  List<Map<String, dynamic>> _steps = const [];
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    if (widget.controller.canCheckBackups) _loadHealth();
  }

  Future<void> _loadHealth() async {
    final result = await widget.controller.request(
      'GET',
      '/api/v1/health/details',
    );
    if (!mounted) return;
    setState(() => _health = result.data);
  }

  Future<void> _export() async {
    setState(() => _busy = true);
    final result = await widget.controller.exportCsv();
    if (!mounted) return;
    setState(() => _busy = false);
    final bytes = result.bytes;
    if (bytes == null) {
      _toast(context, result.error ?? 'Export fehlgeschlagen');
      return;
    }
    final today = DateTime.now().toIso8601String().substring(0, 10);
    try {
      final saved = await FilePicker.saveFile(
        fileName: 'kassensturz-$today.csv',
        bytes: bytes,
        mimeType: 'text/csv',
      );
      if (mounted && saved != null) _toast(context, 'CSV gespeichert');
    } catch (_) {
      if (mounted) _toast(context, 'Die Datei ließ sich nicht speichern.');
    }
  }

  Future<void> _externalBackup() async {
    setState(() {
      _busy = true;
      _steps = const [];
      _result = 'Die Sicherung wird geschrieben und geprüft …';
    });
    final result = await widget.controller.request(
      'POST',
      '/api/v1/health/external-backup',
    );
    if (!mounted) return;
    final r = result.data;
    setState(() {
      _busy = false;
      _result = r == null
          ? result.error
          : r['ok'] == true
          ? '${_text(r['name'])} ist geschrieben und geprüft.'
          : _text(r['message']);
    });
    await _loadHealth();
  }

  Future<void> _check(bool rehearse) async {
    setState(() {
      _busy = true;
      _steps = const [];
      _result = rehearse
          ? 'Die Kopie wird in einem getrennten Ordner geöffnet und durchgerechnet …'
          : 'Wird geprüft …';
    });
    final result = await widget.controller.request(
      'POST',
      rehearse
          ? '/api/v1/health/restore-rehearsal'
          : '/api/v1/health/backup-check',
    );
    if (!mounted) return;
    final r = result.data;
    setState(() {
      _busy = false;
      if (r == null) {
        _result = result.error;
      } else if (r['found'] != true) {
        _result =
            'Es gibt noch keine Sicherungskopie. Die erste entsteht '
            'innerhalb eines Tages von selbst.';
      } else if (rehearse) {
        _result = r['ok'] == true
            ? 'Wiederherstellung aus ${_text(r['name'])} klappt. Dein Bestand '
                  'wurde nicht verändert.'
            : 'Wiederherstellung aus ${_text(r['name'])} klappt nicht.';
        _steps = _list(r['steps']);
      } else {
        _result = r['ok'] == true
            ? '${_text(r['name'])} ist in Ordnung: ${_int(r['transactions'])} '
                  'Buchungen auf ${_int(r['accounts'])} Konten. Aktuell sind es '
                  '${_int(r['live_transactions'])} Buchungen.'
            : '${_text(r['name'])} ist nicht brauchbar: ${_text(r['integrity'])}';
      }
    });
  }

  @override
  Widget build(BuildContext context) {
    final h = _health;
    final backups = h?['backups'] is Map
        ? Map<String, dynamic>.from(h!['backups'] as Map)
        : const <String, dynamic>{};
    final external = h?['external'] is Map
        ? Map<String, dynamic>.from(h!['external'] as Map)
        : null;
    final externalOn = external?['configured'] == true;
    String ageOf(Map<String, dynamic> copies) => copies['newest'] == null
        ? 'noch keine'
        : switch (_int(copies['age_days'])) {
            0 => 'von heute',
            1 => 'von gestern',
            final days => '$days Tage alt',
          };
    final age = ageOf(backups);
    return Scaffold(
      appBar: AppBar(title: const Text('Daten')),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
        children: [
          if (widget.controller.canExport) ...[
            const SectionTitle('Export'),
            const SizedBox(height: 6),
            OutlinedButton.icon(
              onPressed: _busy ? null : _export,
              icon: const Icon(Icons.download_rounded),
              label: const Text('Alle Buchungen als CSV'),
            ),
            const SizedBox(height: 4),
            Text(
              'Die komplette Sicherung mit Datenbank und Belegen lädst du in '
              'der Weboberfläche herunter.',
              style: Theme.of(context).textTheme.bodySmall,
            ),
            const SizedBox(height: 18),
          ],
          if (widget.controller.canCheckBackups) ...[
            const SectionTitle('Zustand'),
            if (h != null) ...[
              EntryRow(
                title: 'Datenbank',
                detail:
                    '${_int(h['transactions'])} Buchungen auf '
                    '${_int(h['accounts'])} Konten',
                amount: h['integrity_ok'] == true ? 'in Ordnung' : 'beschädigt',
              ),
              EntryRow(
                title: 'Sicherungskopien',
                detail: '${_int(backups['count'])} vorhanden, die jüngste $age',
                amount: backups['stale'] == true ? 'veraltet' : 'aktuell',
              ),
              if (external != null)
                EntryRow(
                  title: 'Zweite Sicherung',
                  detail: !externalOn
                      ? 'Verschlüsselt an einem anderen Ort, noch nicht '
                            'eingerichtet'
                      : external['newest'] == null
                      ? 'Noch keine geschrieben'
                      : '${_int(external['count'])} verschlüsselt an einem '
                            'anderen Ort, die jüngste ${ageOf(external)}',
                  amount: !externalOn
                      ? 'aus'
                      : external['stale'] == true
                      ? 'veraltet'
                      : 'aktuell',
                ),
              if (external?['error'] != null) Text(_text(external!['error'])),
            ],
            const SizedBox(height: 8),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                OutlinedButton(
                  onPressed: _busy ? null : () => _check(false),
                  child: const Text('Jüngste Sicherung prüfen'),
                ),
                OutlinedButton(
                  onPressed: _busy ? null : () => _check(true),
                  child: const Text('Wiederherstellung proben'),
                ),
                if (externalOn)
                  OutlinedButton(
                    onPressed: _busy ? null : _externalBackup,
                    child: const Text('Zweite Sicherung schreiben'),
                  ),
              ],
            ),
            const SizedBox(height: 10),
            Text(
              _result ??
                  'Die Prüfung öffnet die jüngste Kopie und kontrolliert sie '
                      'vollständig, ohne etwas zu ändern.',
              style: Theme.of(context).textTheme.bodyMedium,
            ),
            for (final s in _steps)
              Text('${s['ok'] == true ? '✓' : '✗'} ${_text(s['text'])}'),
          ],
        ],
      ),
    );
  }
}
