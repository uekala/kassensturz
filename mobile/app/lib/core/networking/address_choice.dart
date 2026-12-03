import 'dart:async';
import 'dart:io';

/// Welches Netz das Handy gerade nutzt, geschätzt aus seinen
/// Netzwerkschnittstellen. Braucht keine Berechtigung.
class NetworkGuess {
  const NetworkGuess({required this.wifi, required this.mobileData});

  final bool wifi;
  final bool mobileData;

  static final _wifiNames = RegExp(r'^(wlan|swlan|en0$)');
  static final _mobileNames = RegExp(
    r'^(rmnet|ccmni|pdp_ip|v4-rmnet|clat|seth_)',
  );

  factory NetworkGuess.fromInterfaces(
    Iterable<(String, List<InternetAddress>)> interfaces,
  ) {
    var wifi = false, mobileData = false;
    for (final (rawName, addresses) in interfaces) {
      if (addresses.isEmpty) continue;
      final name = rawName.toLowerCase();
      if (_wifiNames.hasMatch(name)) wifi = true;
      if (_mobileNames.hasMatch(name)) mobileData = true;
    }
    return NetworkGuess(wifi: wifi, mobileData: mobileData);
  }

  /// Der aktuelle Stand, oder null, wenn das System nichts verrät.
  static Future<NetworkGuess?> current() async {
    try {
      final list = await NetworkInterface.list().timeout(
        const Duration(seconds: 2),
      );
      if (list.isEmpty) return null;
      return NetworkGuess.fromInterfaces(
        list.map((i) => (i.name, i.addresses)),
      );
    } on Object {
      return null;
    }
  }
}

/// Interne Adresse (Heimnetz) und externe Adresse (unterwegs) desselben
/// Servers. Entscheidet, welche zuerst versucht wird: im WLAN die interne,
/// über mobile Daten die externe, sonst die, die zuletzt funktioniert hat.
/// Ist die erste nicht erreichbar, nimmt der Aufrufer die nächste.
class AddressChoice {
  AddressChoice({
    Future<NetworkGuess?> Function()? network,
    DateTime Function()? clock,
  }) : _network = network ?? NetworkGuess.current,
       _clock = clock ?? DateTime.now;

  /// Nach einem Fehlschlag wird die interne Adresse so lange erst als zweite
  /// versucht, damit ein fremdes WLAN nicht jede Anfrage bremst.
  static const internalPause = Duration(minutes: 2);

  final Future<NetworkGuess?> Function() _network;
  final DateTime Function() _clock;
  String? _external;
  String? _internal;
  String? _active;
  DateTime? _internalFailedAt;

  String? get internal => _internal;

  /// Setzt das Adresspaar der gekoppelten Sitzung; null entfernt es.
  void use({String? external, String? internal}) {
    final value = internal?.trim() ?? '';
    final nextInternal = value.isEmpty ? null : value;
    if (external == _external && nextInternal == _internal) return;
    _external = external;
    _internal = nextInternal;
    _active = null;
    _internalFailedAt = null;
  }

  /// Die Adresse, über die der Server zuletzt geantwortet hat.
  String? get active => _active;

  bool isInternal(String origin) => origin == _internal;

  /// Reihenfolge der Adressen für eine Anfrage an [external].
  Future<List<String>> order(String external) async {
    final internal = _internal;
    if (internal == null || internal == external || external != _external) {
      return [external];
    }
    final failed = _internalFailedAt;
    if (failed != null && _clock().difference(failed) < internalPause) {
      return [external, internal];
    }
    final net = await _network();
    if (net != null && net.wifi) return [internal, external];
    if (net != null && net.mobileData) return [external, internal];
    return _active == internal ? [internal, external] : [external, internal];
  }

  void succeeded(String origin) {
    _active = origin;
    if (origin == _internal) _internalFailedAt = null;
  }

  void failed(String origin) {
    if (origin == _internal) _internalFailedAt = _clock();
  }
}

/// [uri] mit Schema, Host und Port von [origin].
Uri withOrigin(Uri uri, String origin) {
  final target = Uri.parse(origin);
  return uri.replace(
    scheme: target.scheme,
    host: target.host,
    port: target.port,
  );
}
