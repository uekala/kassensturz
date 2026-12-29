import 'dart:convert';
import 'dart:typed_data';

import 'package:image_picker/image_picker.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/design/app_theme.dart';
import '../../core/design/klar_tint.dart';
import '../../core/networking/mobile_connection_controller.dart';

const _icons = {
  'wallet': (Icons.account_balance_wallet_outlined, 'Portemonnaie'),
  'bank': (Icons.account_balance_outlined, 'Bank'),
  'card': (Icons.credit_card_outlined, 'Kreditkarte'),
  'savings': (Icons.savings_outlined, 'Sparschwein'),
  'depot': (Icons.show_chart, 'Diagramm'),
  'home': (Icons.home_outlined, 'Haus'),
  'car': (Icons.directions_car_outlined, 'Auto'),
  'cash': (Icons.payments_outlined, 'Bargeld'),
};

/// Dieselben Farben wie die Gruppen auf der Konten-Seite.
KlarTint _tintFor(String kind) => switch (kind) {
  'tagesgeld' || 'sparkonto' || 'festgeld' || 'vl' => KlarTint.green,
  'depot' => KlarTint.violet,
  'immobilie' => KlarTint.sky,
  'fahrzeug' || 'taschengeld' => KlarTint.yellow,
  'kredit' => KlarTint.pink,
  _ => KlarTint.blue,
};

String _iconFor(String kind) => switch (kind) {
  'giro' || 'kredit' => 'bank',
  'kreditkarte' => 'card',
  'tagesgeld' || 'sparkonto' || 'festgeld' || 'vl' => 'savings',
  'depot' => 'depot',
  'immobilie' => 'home',
  'fahrzeug' => 'car',
  'bargeld' => 'cash',
  _ => 'wallet',
};

class AccountAvatar extends StatefulWidget {
  const AccountAvatar({
    required this.controller,
    required this.account,
    this.localImage,
    super.key,
  });

  final MobileConnectionController controller;
  final Map<String, dynamic> account;
  final Uint8List? localImage;

  @override
  State<AccountAvatar> createState() => _AccountAvatarState();
}

class _AccountAvatarState extends State<AccountAvatar> {
  Future<Uint8List?>? _image;

  @override
  void initState() {
    super.initState();
    _updateImage();
  }

  void _updateImage() {
    final id = widget.account['id'];
    _image = id is int && widget.account['account_image_revision'] is String
        ? widget.controller.loadAccountImage(id)
        : null;
  }

  @override
  void didUpdateWidget(covariant AccountAvatar oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.controller != oldWidget.controller ||
        widget.account['id'] != oldWidget.account['id'] ||
        widget.account['account_image_revision'] !=
            oldWidget.account['account_image_revision']) {
      _updateImage();
    }
  }

  @override
  Widget build(BuildContext context) {
    final kind = widget.account['type'] as String? ?? 'giro';
    final icon =
        _icons[widget.account['account_icon']] ?? _icons[_iconFor(kind)]!;
    final colors = _tintFor(kind).of(context);
    final fallback = Icon(icon.$1, size: 20, color: colors.strong);
    return ExcludeSemantics(
      child: ClipRRect(
        borderRadius: BorderRadius.circular(9),
        child: SizedBox.square(
          dimension: 36,
          child: ColoredBox(
            color: colors.soft,
            child: FutureBuilder<Uint8List?>(
              key: ValueKey((
                widget.account['id'],
                widget.account['account_image_revision'],
              )),
              future: _image,
              builder: (context, snapshot) {
                final bytes =
                    widget.localImage ??
                    (_image == null ? null : snapshot.data);
                return bytes == null
                    ? fallback
                    : Image.memory(
                        bytes,
                        fit: BoxFit.cover,
                        cacheWidth: 96,
                        errorBuilder: (context, error, stack) => fallback,
                      );
              },
            ),
          ),
        ),
      ),
    );
  }
}

class AccountAppearanceEditor extends StatefulWidget {
  const AccountAppearanceEditor({
    required this.controller,
    required this.account,
    required this.kind,
    this.enabled = true,
    super.key,
  });

  final MobileConnectionController controller;
  final Map<String, dynamic> account;
  final String kind;
  final bool enabled;

  @override
  State<AccountAppearanceEditor> createState() =>
      AccountAppearanceEditorState();
}

class AccountAppearanceEditorState extends State<AccountAppearanceEditor> {
  final _newCategory = TextEditingController();
  final _categories = <int, String>{};
  late int _category = widget.account['account_category_id'] as int? ?? 0;
  late String _icon = widget.account['account_icon'] as String? ?? '';
  late bool _include = widget.account['in_net_worth'] != false;
  Uint8List? _image;
  bool _imageChanged = false;
  bool _createCategory = false;
  bool busy = false;
  String? _error;

  Map<String, dynamic> get changes => {
    if (_category != (widget.account['account_category_id'] ?? 0))
      'account_category_id': _category == 0 ? null : _category,
    if (_icon != (widget.account['account_icon'] ?? ''))
      'account_icon': _icon.isEmpty ? null : _icon,
    if (_include != (widget.account['in_net_worth'] != false))
      'in_net_worth': _include,
    if (_imageChanged)
      'account_image': _image == null ? null : base64Encode(_image!),
  };

  @override
  void initState() {
    super.initState();
    final name = widget.account['account_category_name'];
    if (_category != 0 && name is String) _categories[_category] = name;
    _loadCategories();
  }

  @override
  void dispose() {
    _newCategory.dispose();
    super.dispose();
  }

  Future<void> _loadCategories() async {
    final response = await widget.controller.loadAccountCategories();
    if (!mounted) return;
    setState(() {
      for (final item in response.items) {
        if (item case {'id': final int id, 'name': final String name}) {
          _categories[id] = name;
        }
      }
      if (response.error != null) _error = response.error;
    });
  }

  Future<void> _saveCategory() async {
    final name = _newCategory.text.trim();
    if (name.isEmpty) return;
    setState(() {
      busy = true;
      _error = null;
    });
    final response = await widget.controller.createAccountCategory(name);
    if (!mounted) return;
    setState(() {
      busy = false;
      _error = response.error;
      if (response.id case final int id) {
        _categories[id] = name;
        _category = id;
        _createCategory = false;
        _newCategory.clear();
      }
    });
  }

  Future<void> _chooseImage() async {
    setState(() {
      busy = true;
      _error = null;
    });
    try {
      final file = await ImagePicker().pickImage(
        source: ImageSource.gallery,
        maxWidth: 512,
        maxHeight: 512,
        imageQuality: 85,
      );
      if (file == null || !mounted) return;
      if (await file.length() > 256 * 1024) {
        throw const FormatException(
          'Das Bild darf höchstens 256 KB groß sein.',
        );
      }
      final bytes = await file.readAsBytes();
      if (mounted) {
        setState(() {
          _image = bytes;
          _imageChanged = true;
        });
      }
    } on FormatException catch (error) {
      if (mounted) setState(() => _error = error.message);
    } on Object {
      if (mounted) {
        setState(() => _error = 'Das Bild konnte nicht geöffnet werden.');
      }
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final enabled = widget.enabled && !busy;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        InputDecorator(
          decoration: const InputDecoration(labelText: 'Kontokategorie'),
          child: DropdownButtonHideUnderline(
            child: DropdownButton<int>(
              value: _categories.containsKey(_category) ? _category : 0,
              isExpanded: true,
              items: [
                const DropdownMenuItem(
                  value: 0,
                  child: Text('Automatisch nach Kontoart'),
                ),
                for (final entry in _categories.entries)
                  DropdownMenuItem(
                    value: entry.key,
                    child: Text(entry.value, overflow: TextOverflow.ellipsis),
                  ),
              ],
              onChanged: enabled
                  ? (value) => setState(() => _category = value ?? 0)
                  : null,
            ),
          ),
        ),
        TextButton(
          onPressed: enabled
              ? () => setState(() => _createCategory = !_createCategory)
              : null,
          child: const Text('Kontokategorie anlegen'),
        ),
        if (_createCategory) ...[
          TextField(
            controller: _newCategory,
            enabled: enabled,
            maxLength: 48,
            decoration: const InputDecoration(
              labelText: 'Name der Kontokategorie',
            ),
          ),
          TextButton(
            onPressed: enabled ? _saveCategory : null,
            child: const Text('Kategorie speichern'),
          ),
        ],
        Row(
          children: [
            AccountAvatar(
              controller: widget.controller,
              account: {
                ...widget.account,
                'type': widget.kind,
                'account_icon': _icon.isEmpty ? null : _icon,
                if (_imageChanged) 'account_image_revision': null,
              },
              localImage: _image,
            ),
            const SizedBox(width: 12),
            Expanded(
              child: DropdownButtonFormField<String>(
                initialValue: _icon,
                decoration: const InputDecoration(labelText: 'Kontosymbol'),
                items: [
                  const DropdownMenuItem(value: '', child: Text('Automatisch')),
                  for (final entry in _icons.entries)
                    DropdownMenuItem(
                      value: entry.key,
                      child: Text(entry.value.$2),
                    ),
                ],
                onChanged: enabled
                    ? (value) => setState(() => _icon = value ?? '')
                    : null,
              ),
            ),
          ],
        ),
        Wrap(
          children: [
            TextButton(
              onPressed: enabled ? _chooseImage : null,
              child: const Text('Kontobild auswählen'),
            ),
            if (_image != null ||
                (!_imageChanged &&
                    widget.account['account_image_revision'] != null))
              TextButton(
                onPressed: enabled
                    ? () => setState(() {
                        _image = null;
                        _imageChanged = true;
                      })
                    : null,
                child: const Text('Bild entfernen'),
              ),
          ],
        ),
        SwitchListTile(
          contentPadding: EdgeInsets.zero,
          title: const Text('Im Nettovermögen berücksichtigen'),
          value: _include,
          onChanged: enabled
              ? (value) => setState(() => _include = value)
              : null,
        ),
        if (_error case final String error)
          Text(error, style: TextStyle(color: KlarColors.of(context).warn)),
      ],
    );
  }
}
