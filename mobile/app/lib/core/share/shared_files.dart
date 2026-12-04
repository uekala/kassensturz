import 'dart:async';
import 'dart:io';

import 'package:receive_sharing_intent/receive_sharing_intent.dart';

import '../../features/accounts/statement_import.dart';

/// Dateien, die eine andere App über „Teilen“ an Kassensturz schickt.
abstract class SharedFileSource {
  /// Was beim Start der App schon geteilt wurde.
  Future<List<String>> initial();

  /// Was geteilt wird, während die App läuft.
  Stream<List<String>> get updates;

  /// Liest eine geteilte Datei in den Speicher und räumt die Kopie weg.
  Future<PickedStatement?> read(String path);

  /// Sagt Android, dass die geteilten Dateien angekommen sind.
  Future<void> done();
}

/// Die echte Quelle über das Paket receive_sharing_intent. Android legt eine
/// geteilte Datei als Kopie in den Cache der App; [readSharedFile] liest sie
/// und löscht die Kopie gleich wieder, damit keine Finanzdaten liegen bleiben.
class PluginSharedFileSource implements SharedFileSource {
  @override
  Future<List<String>> initial() async =>
      _paths(await ReceiveSharingIntent.instance.getInitialMedia());

  @override
  Stream<List<String>> get updates =>
      ReceiveSharingIntent.instance.getMediaStream().map(_paths);

  @override
  Future<PickedStatement?> read(String path) => readSharedFile(path);

  @override
  Future<void> done() async {
    await ReceiveSharingIntent.instance.reset();
  }

  static List<String> _paths(List<SharedMediaFile> files) => [
    for (final file in files)
      if (file.type == SharedMediaType.file ||
          file.type == SharedMediaType.image)
        file.path,
  ];
}

/// Ob ein Pfad im Cache dieser App liegt; nur dort löscht die App selbst.
bool isAppCacheCopy(String path) =>
    path.contains('/cache/') && !path.startsWith('/storage/');

/// Liest eine geteilte Datei in den Speicher und löscht die Kopie im Cache.
Future<PickedStatement?> readSharedFile(String path) async {
  final file = File(path);
  try {
    final bytes = await file.readAsBytes();
    final name = path.split('/').last;
    return PickedStatement(
      name: name.isEmpty ? 'geteilte Datei' : name,
      bytes: bytes,
    );
  } finally {
    if (isAppCacheCopy(path)) {
      try {
        await file.delete();
      } on Object {
        // Der Cache wird von Android ohnehin geleert.
      }
    }
  }
}
