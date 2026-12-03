import 'package:material_ui/material_ui.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

/// Privatmodus: Alle Beträge erscheinen als „••• €“, etwa um die App jemandem
/// zu zeigen, ohne die eigenen Zahlen preiszugeben. Gilt nur auf diesem Handy
/// und bleibt über einen Neustart der App erhalten.
class PrivacyMode {
  PrivacyMode._();

  static const hiddenAmount = '••• €';
  static const _key = 'privacy_mode';
  static const _storage = FlutterSecureStorage();

  /// Ob Beträge gerade verborgen sind. Das Umschalten baut die App neu auf.
  static final ValueNotifier<bool> hidden = ValueNotifier(false);

  /// Liest den gespeicherten Schalter. Ein Speicher, der nicht antwortet,
  /// lässt den Privatmodus aus, statt die App aufzuhalten.
  static Future<void> load({Future<String?> Function()? read}) async {
    try {
      final value = await (read ?? () => _storage.read(key: _key))().timeout(
        const Duration(seconds: 3),
      );
      hidden.value = value == 'on';
    } on Object {
      hidden.value = false;
    }
  }

  static Future<void> set(
    bool value, {
    Future<void> Function(String value)? write,
  }) async {
    hidden.value = value;
    try {
      await (write ?? (v) => _storage.write(key: _key, value: v))(
        value ? 'on' : 'off',
      );
    } on Object {
      // Nicht gespeichert: Der Schalter gilt dann bis zum nächsten Start.
    }
  }

  static final _amount = RegExp(
    r'(?:[−+-]\s?)?\d{1,3}(?:\.\d{3})*(?:,\d{1,2})?\s?€',
  );

  /// Verbirgt Beträge in Sätzen, die der Server schon fertig schickt
  /// („Zuletzt 12,99 € statt 9,99 €“). Ohne Privatmodus bleibt der Text, wie er ist.
  static String mask(String text) {
    if (!hidden.value || !text.contains('€')) return text;
    return text.replaceAll(_amount, hiddenAmount);
  }
}

/// Baut beim Umschalten des Privatmodus alles darunter neu auf, auch offene
/// Seiten und Blätter, ohne Zustand oder Navigation zu verlieren.
class PrivacyScope extends StatefulWidget {
  const PrivacyScope({required this.child, super.key});

  final Widget child;

  @override
  State<PrivacyScope> createState() => _PrivacyScopeState();
}

class _PrivacyScopeState extends State<PrivacyScope> {
  @override
  void initState() {
    super.initState();
    PrivacyMode.hidden.addListener(_rebuildAll);
  }

  @override
  void dispose() {
    PrivacyMode.hidden.removeListener(_rebuildAll);
    super.dispose();
  }

  void _rebuildAll() {
    if (!mounted) return;
    void mark(Element element) {
      element.markNeedsBuild();
      element.visitChildren(mark);
    }

    (context as Element).visitChildren(mark);
  }

  @override
  Widget build(BuildContext context) => widget.child;
}

/// Das Auge oben: verbirgt oder zeigt alle Beträge.
class PrivacyButton extends StatelessWidget {
  const PrivacyButton({super.key});

  @override
  Widget build(BuildContext context) {
    return ValueListenableBuilder<bool>(
      valueListenable: PrivacyMode.hidden,
      builder: (context, hidden, _) => IconButton(
        tooltip: hidden ? 'Beträge zeigen' : 'Beträge verbergen',
        isSelected: hidden,
        onPressed: () {
          PrivacyMode.set(!hidden);
          ScaffoldMessenger.maybeOf(context)
            ?..hideCurrentSnackBar()
            ..showSnackBar(
              SnackBar(
                content: Text(
                  hidden
                      ? 'Beträge werden wieder gezeigt'
                      : 'Privatmodus an: Beträge sind verborgen',
                ),
                duration: const Duration(seconds: 2),
              ),
            );
        },
        icon: Icon(
          hidden ? Icons.visibility_off_outlined : Icons.visibility_outlined,
          size: 22,
        ),
      ),
    );
  }
}
