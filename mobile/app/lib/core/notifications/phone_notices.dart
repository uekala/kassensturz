import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

/// Was sich einzeln ein- und ausschalten lässt.
enum NoticeKind {
  bookings('bookings', 'Neue Buchungen', 'Was der Bankabruf gebracht hat'),
  hints(
    'hints',
    'Warnungen und Fristen',
    'Konto knapp, Budget überschritten, Kündigungsfrist, Abruf braucht dich',
  ),
  reviews('reviews', 'Rückblicke', 'Sonntags deine Woche, dazu der Monat');

  const NoticeKind(this.id, this.label, this.detail);

  final String id;
  final String label;
  final String detail;
}

/// Ob das Handy sich selbst meldet und womit.
class NoticeState {
  const NoticeState({required this.on, required this.kinds});

  final bool on;
  final Set<NoticeKind> kinds;
}

/// Mitteilungen, die das Handy selbst beim Server abholt und anzeigt.
///
/// Den Abruf im Hintergrund macht `Mitteilungen.kt` auf der Android-Seite, auch
/// wenn die App zu ist. Er benutzt einen eigenen Schlüssel, weil sich die
/// Anmeldung der App bei jedem Erneuern ändert.
class PhoneNotices {
  PhoneNotices({
    bool? supported,
    Future<String?> Function()? readOffer,
    Future<void> Function(String value)? writeOffer,
  }) : supported =
           supported ??
           (Platform.isAndroid &&
               !Platform.environment.containsKey('FLUTTER_TEST')),
       _readOffer = readOffer ?? (() => _storage.read(key: _offerKey)),
       _writeOffer =
           writeOffer ?? ((v) => _storage.write(key: _offerKey, value: v));

  static const channel = MethodChannel('kassensturz/mitteilungen');
  static const _storage = FlutterSecureStorage();
  static const _offerKey = 'notices_offer';

  /// Nur auf Android; iOS lässt Apps nicht regelmäßig nachsehen.
  final bool supported;
  final Future<String?> Function() _readOffer;
  final Future<void> Function(String value) _writeOffer;

  /// Null, bis [load] einmal geantwortet hat.
  final ValueNotifier<NoticeState?> state = ValueNotifier(null);

  /// Ob die Übersicht einmal auf die Mitteilungen hinweisen darf.
  final ValueNotifier<bool> offer = ValueNotifier(false);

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

  Future<void> load() async {
    final answer = await _call<Map<Object?, Object?>>('state');
    if (answer == null) return;
    final kinds = answer['kinds'];
    state.value = NoticeState(
      on: answer['on'] == true,
      kinds: {
        for (final kind in NoticeKind.values)
          if (kinds is! List || kinds.contains(kind.id)) kind,
      },
    );
  }

  /// Sieht nach, ob der einmalige Hinweis noch aussteht.
  Future<void> loadOffer() async {
    await load();
    if (state.value?.on != false) return;
    try {
      offer.value = await _readOffer() == null;
    } on Object {
      offer.value = false;
    }
  }

  /// Der Hinweis kommt danach nie wieder.
  Future<void> closeOffer() async {
    offer.value = false;
    try {
      await _writeOffer('done');
    } on Object {
      // Nicht gespeichert heißt nur: Er kommt noch einmal.
    }
  }

  /// Fragt bei Android nach der Erlaubnis; ohne Antwort gilt sie als verweigert.
  Future<bool> askPermission() async =>
      await _call<bool>('askPermission') ?? false;

  Future<void> turnOn({
    required String url,
    required String token,
    required int after,
    required bool private,
    String? internal,
  }) async {
    await _call<void>('turnOn', {
      'url': url,
      'internal': internal,
      'token': token,
      'after': after,
      'private': private,
    });
    await load();
    await closeOffer();
  }

  Future<void> turnOff() async {
    await _call<void>('turnOff');
    await load();
  }

  Future<void> setKinds(Set<NoticeKind> kinds) async {
    await _call<void>('setKinds', {
      'kinds': [for (final kind in kinds) kind.id],
    });
    await load();
  }

  /// Ruft [onTarget] mit der Seite auf, zu der eine angetippte Mitteilung führt,
  /// beim Start der App und während sie läuft.
  Future<void> listen(void Function(String target) onTarget) async {
    if (!supported) return;
    Future<void> take() async {
      final target = await _call<String>('takeTarget');
      if (target != null) onTarget(target);
    }

    channel.setMethodCallHandler((call) async {
      if (call.method == 'opened') await take();
    });
    await take();
  }

  Future<void> setInternal(String? url) =>
      _call<void>('setInternal', {'internal': url});

  /// Im Privatmodus stehen auch in Mitteilungen keine Beträge.
  Future<void> setPrivate(bool value) =>
      _call<void>('setPrivate', {'private': value});

  Future<void> openSettings() => _call<void>('openSettings');
}
