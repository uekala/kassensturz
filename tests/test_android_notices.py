"""Android-Vorbereitung für die Mitteilungen der App."""
import subprocess
import sys
import xml.etree.ElementTree as ET

from test_android_app_lock import ACTIVITY, TOOL, _project

ANDROID = "{http://schemas.android.com/apk/res/android}"


def _run(name, main):
    return subprocess.run([sys.executable, str(TOOL / name), str(main)], check=False, capture_output=True, text=True)


def test_connects_the_activity_and_registers_the_job_once(tmp_path):
    main = _project(tmp_path)
    assert _run("configure-android-app-lock.py", main).returncode == 0
    for _ in range(2):  # zweimal: das Skript darf nichts doppelt eintragen
        done = _run("configure-android-notices.py", main)
        assert done.returncode == 0, done.stderr
    folder = main / "kotlin" / "de"
    activity = (folder / "MainActivity.kt").read_text("utf-8")
    assert activity.count("Mitteilungen.attach(") == 1 and activity.count("Mitteilungen.permissionAnswered(") == 1
    assert activity.count("Mitteilungen.opened(intent)") == 1 and activity.count("import android.content.Intent\n") == 1
    assert activity.count("import io.flutter.embedding.engine.FlutterEngine") == 1
    assert "setRecentsScreenshotEnabled(false)" in activity and activity.count("{") == activity.count("}")
    source = (folder / "Mitteilungen.kt").read_text("utf-8")
    assert source.startswith("package de.uekala.kassensturz.kassensturz_mobile\n") and "__PACKAGE__" not in source
    manifest = ET.parse(main / "AndroidManifest.xml").getroot()
    names = [p.get(ANDROID + "name") for p in manifest.findall("uses-permission")]
    for permission in ("POST_NOTIFICATIONS", "ACCESS_NETWORK_STATE", "RECEIVE_BOOT_COMPLETED"):
        assert names.count(f"android.permission.{permission}") == 1
    (service,) = manifest.findall("application/service")
    assert service.get(ANDROID + "name") == ".MitteilungenJob" and service.get(ANDROID + "exported") == "false"
    assert service.get(ANDROID + "permission") == "android.permission.BIND_JOB_SERVICE"
    (receiver,) = manifest.findall("application/receiver")
    assert receiver.get(ANDROID + "name") == ".MitteilungenWahl" and receiver.get(ANDROID + "exported") == "false"
    ET.parse(main / "res" / "drawable" / "ic_mitteilung.xml")


def test_fails_loudly_without_the_app_lock_step(tmp_path):
    main = _project(tmp_path)
    done = _run("configure-android-notices.py", main)
    assert done.returncode == 1 and "unerwartete Form" in done.stderr
    assert (main / "kotlin" / "de" / "MainActivity.kt").read_text("utf-8") == ACTIVITY
