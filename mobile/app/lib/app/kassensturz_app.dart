import 'package:material_ui/material_ui.dart';
import 'package:quick_actions/quick_actions.dart';

import '../core/design/app_appearance.dart';
import '../core/design/app_theme.dart';
import '../core/networking/mobile_connection_controller.dart';
import '../core/notifications/phone_notices.dart';
import '../core/privacy.dart';
import '../core/share/shared_files.dart';
import '../core/security/app_lock.dart';
import '../core/update/update_check.dart';
import '../features/accounts/statement_import.dart';
import '../features/transactions/receipts_section.dart';
import 'kassensturz_shell.dart';

class KassensturzApp extends StatelessWidget {
  const KassensturzApp({
    super.key,
    this.mobileConnectionController,
    this.updateChecker,
    this.appLock,
    this.phoneNotices,
    this.quickActions,
    this.sharedFiles,
    this.receiptPicker,
    this.statementPicker = pickStatementFile,
  });

  /// Woher ein Kontoauszug kommt; Tests geben ihre eigene Quelle.
  final StatementPicker statementPicker;

  /// Woher das Foto eines Kassenbons kommt; Tests geben ihre eigene Quelle.
  final ReceiptPicker? receiptPicker;

  /// Dateien über „Teilen“; Tests geben ihre eigene Quelle.
  final SharedFileSource? sharedFiles;

  /// Kürzel am App-Symbol; Tests geben ihre eigenen.
  final QuickActions? quickActions;

  /// Fingerprint lock; tests pass their own.
  final AppLock? appLock;

  /// Mitteilungen des Handys; Tests geben ihre eigenen.
  final PhoneNotices? phoneNotices;

  /// Sucht nach neueren App-Releases; Tests geben ihre eigene Prüfung mit.
  final UpdateChecker? updateChecker;

  /// Ohne Controller startet die App ungekoppelt mit einer Sitzung im Speicher.
  final MobileConnectionController? mobileConnectionController;

  @override
  Widget build(BuildContext context) {
    final lock = appLock ?? AppLock();
    return ValueListenableBuilder<Appearance>(
      valueListenable: AppAppearance.preferences,
      builder: (context, appearance, home) => MaterialApp(
        title: 'Kassensturz',
        debugShowCheckedModeBanner: false,
        theme: AppTheme.light(appearance.accent),
        darkTheme: AppTheme.dark(appearance.accent),
        themeMode: appearance.mode,
        // Über dem Navigator, damit die Sperre auch offene Seiten und Blätter abdeckt.
        builder: (context, child) => PrivacyScope(
          child: AppLockGate(
            lock: lock,
            child: child ?? const SizedBox.shrink(),
          ),
        ),
        home: home,
      ),
      child: KassensturzShell(
        mobileConnectionController: mobileConnectionController,
        updateChecker: updateChecker,
        appLock: lock,
        phoneNotices: phoneNotices,
        quickActions: quickActions,
        sharedFiles: sharedFiles,
        receiptPicker: receiptPicker,
        statementPicker: statementPicker,
      ),
    );
  }
}
