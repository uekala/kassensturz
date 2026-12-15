import 'dart:io';

import 'package:flutter/services.dart';

/// Mitteilungen, die das Handy selbst beim Server abholt und anzeigt.
///
/// Den Abruf im Hintergrund macht `Mitteilungen.kt` auf der Android-Seite, auch
/// wenn die App zu ist. Er benutzt einen eigenen Schlüssel, weil sich die
/// Anmeldung der App bei jedem Erneuern ändert.
class PhoneNotices {
  PhoneNotices({bool? supported})
    : supported =
          supported ??
          (Platform.isAndroid &&
              !Platform.environment.containsKey('FLUTTER_TEST'));

  static const channel = MethodChannel('kassensturz/mitteilungen');

  /// Nur auf Android; iOS lässt Apps nicht regelmäßig nachsehen.
  final bool supported;

  Future<T?> _call<T>(String method, [Map<String, Object?>? arguments]) async {
    if (!supported) return null;
    try {
      return await channel.invokeMethod<T>(method, arguments);
    } on PlatformException {
      return null;
    } on MissingPluginException {
      return null;
    }
  }

  Future<bool> get isOn async => await _call<bool>('isOn') ?? false;

  /// Fragt bei Android nach der Erlaubnis; ohne Antwort gilt sie als verweigert.
  Future<bool> askPermission() async =>
      await _call<bool>('askPermission') ?? false;

  Future<void> turnOn({
    required String url,
    required String token,
    required int after,
    required bool private,
    String? internal,
  }) => _call<void>('turnOn', {
    'url': url,
    'internal': internal,
    'token': token,
    'after': after,
    'private': private,
  });

  Future<void> turnOff() => _call<void>('turnOff');

  Future<void> setInternal(String? url) =>
      _call<void>('setInternal', {'internal': url});

  /// Im Privatmodus stehen auch in Mitteilungen keine Beträge.
  Future<void> setPrivate(bool value) =>
      _call<void>('setPrivate', {'private': value});

  Future<void> openSettings() => _call<void>('openSettings');
}
