set -uo pipefail
export ANDROID_AVD_HOME="$HOME/.android/avd"; mkdir -p "$ANDROID_AVD_HOME"
P=de.uekala.kassensturz.kassensturz_mobile
export PATH="$ANDROID_HOME/platform-tools:$ANDROID_HOME/emulator:$ANDROID_HOME/cmdline-tools/latest/bin:$PATH"
echo 'KERNEL=="kvm", GROUP="kvm", MODE="0666", OPTIONS+="static_node=kvm"' | sudo tee /etc/udev/rules.d/99-kvm.rules >/dev/null
sudo udevadm control --reload-rules; sudo udevadm trigger --name-match=kvm
I="system-images;android-35;default;x86_64"
yes | sdkmanager --install emulator platform-tools "$I" >/dev/null 2>&1
echo no | avdmanager create avd -n probe -k "$I" -d pixel_6 >/dev/null
python3 probe/server.py > probe/aus/server.txt 2>&1 &
SERVER=$!
emulator -avd probe -no-window -no-audio -no-boot-anim -gpu swiftshader_indirect -no-snapshot > probe/aus/emulator.txt 2>&1 &
EMU=$!
sleep 20; if ! kill -0 $EMU 2>/dev/null; then cat probe/aus/emulator.txt; avdmanager list avd; ls -R "$ANDROID_HOME/system-images" | head -20; df -h /; kill $SERVER; exit 1; fi
timeout 400 adb wait-for-device shell 'while [ "$(getprop sys.boot_completed)" != 1 ]; do sleep 2; done'; sleep 15
tail -5 probe/aus/emulator.txt
adb install -r mobile/app/build/app/outputs/flutter-apk/app-debug.apk
adb shell pm grant $P android.permission.POST_NOTIFICATIONS
prefs() { # Schlüssel, Privatmodus
  cat > /tmp/m.xml <<X
<?xml version='1.0' encoding='utf-8' standalone='yes' ?>
<map><string name="url">https://10.0.2.2:8443</string><string name="internal">https://10.0.2.2:9</string><string name="token">$1</string><long name="after" value="4" /><boolean name="private" value="$2" /><set name="kinds"><string>bookings</string><string>hints</string></set></map>
X
  adb push /tmp/m.xml /data/local/tmp/m.xml >/dev/null; adb shell chmod 644 /data/local/tmp/m.xml
  adb shell "run-as $P sh -c 'mkdir -p shared_prefs && cat /data/local/tmp/m.xml > shared_prefs/mitteilungen.xml'"
}
zeige() { adb shell dumpsys notification --noredact | grep -E 'NotificationRecord.*kassensturz|android.(title|text|bigText)=' | sort -u | head -40; }
stand() { adb shell "run-as $P cat shared_prefs/mitteilungen.xml"; echo; }
echo "== 1 App starten, Auftrag wird eingetragen"
prefs gut false
adb shell am start -W -n $P/.MainActivity; sleep 25
adb exec-out screencap -p > probe/aus/1-app.png
adb shell dumpsys jobscheduler $P | grep -iE 'JOB #|PERIODIC|persisted|connectivity' | head
echo "== 2 App im Hintergrund beendet, Auftrag läuft"
adb shell input keyevent HOME; sleep 3; adb shell am kill $P; sleep 2; echo "Prozess: [$(adb shell pidof $P)]"
adb shell cmd jobscheduler run -f $P 4711; sleep 25
zeige; stand
adb shell cmd statusbar expand-notifications; sleep 4; adb exec-out screencap -p > probe/aus/2-mitteilungen.png
cat > /tmp/punkt.py <<'PY'
import re, sys
for node in re.findall(r"<node [^>]*>", sys.stdin.read()):
    if f'text="{sys.argv[1]}"' in node:
        a, b, c, d = map(int, re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', node).groups())
        print((a + c) // 2, (b + d) // 2); break
PY
ziele() { timeout 30 adb logcat -d -s KSPROBE | grep -c Ziel; }
tippe() {
  for mal in 1 2 3; do
    adb shell cmd statusbar expand-notifications; sleep 3
    adb shell uiautomator dump /sdcard/u.xml >/dev/null 2>&1
    XY=$(adb shell cat /sdcard/u.xml | python3 /tmp/punkt.py "$1"); echo "Versuch $mal, Punkt [$XY]"
    vorher=$(ziele); [ -n "$XY" ] && adb shell input tap $XY; sleep 10
    [ "$(ziele)" -gt "$vorher" ] && break
  done
  timeout 30 adb logcat -d -s KSPROBE | grep Ziel
  adb shell dumpsys activity activities | grep -E 'topResumedActivity' | head -1
}
adb logcat -c
echo "== 2b antippen bei beendeter App"; adb shell am kill $P; adb shell input keyevent HOME; sleep 2; echo "Prozess: [$(adb shell pidof $P)]"; tippe "Vertrag wird teurer"
echo "== 2c antippen bei laufender App"; tippe "2 neue Buchungen"
echo "== 3 nochmal: nichts Neues"
adb shell cmd jobscheduler run -f $P 4711; sleep 10; stand
echo "== 4 Privatmodus"
adb shell cmd statusbar collapse; adb shell am force-stop $P; prefs gut true
adb shell am start -W -n $P/.MainActivity >/dev/null; sleep 12
# die App meldet ihren eigenen Stand (aus); hier nur die Anzeige prüfen
adb shell am force-stop $P; prefs gut true; adb shell cmd notification snooze >/dev/null 2>&1
adb shell am start -W -n $P/.MainActivity >/dev/null; sleep 2
stand
echo "== 5 abgemeldet: 401 schaltet aus"
adb shell am force-stop $P; prefs falsch false
adb shell am start -W -n $P/.MainActivity >/dev/null; sleep 8
adb shell cmd jobscheduler run -f $P 4711; sleep 20; stand
adb shell dumpsys jobscheduler $P | grep -c 'JOB #' || true
echo "== Abstürze"; timeout 60 adb logcat -d | grep -E 'FATAL|AndroidRuntime' | head -20
echo "== Ziele"; timeout 60 adb logcat -d -s KSPROBE | tail -5
cat probe/aus/server.txt
kill $SERVER $EMU; adb kill-server; sleep 3; kill -9 $EMU 2>/dev/null; exit 0
