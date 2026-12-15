set -euo pipefail
mkdir -p probe/tls probe/aus; cd probe/tls
openssl req -x509 -newkey rsa:2048 -nodes -days 2 -keyout ca.key -out ca.pem -subj "/CN=Probe CA" -addext "basicConstraints=critical,CA:TRUE" 2>/dev/null
openssl req -newkey rsa:2048 -nodes -keyout s.key -out s.csr -subj "/CN=probe" 2>/dev/null
printf 'subjectAltName=IP:10.0.2.2\nbasicConstraints=CA:FALSE\n' > ext
openssl x509 -req -in s.csr -CA ca.pem -CAkey ca.key -CAcreateserial -days 2 -extfile ext -out s.pem 2>/dev/null
cd ../../mobile/app
bash tool/bootstrap-platforms.sh
D=android/app/src/debug; mkdir -p $D/res/xml $D/res/raw
cp ../../probe/tls/ca.pem $D/res/raw/probe_ca.pem
cat > $D/res/xml/probe_net.xml <<X
<network-security-config><base-config><trust-anchors><certificates src="system"/><certificates src="@raw/probe_ca"/></trust-anchors></base-config></network-security-config>
X
sed -i 's#</manifest>#<application android:networkSecurityConfig="@xml/probe_net"/></manifest>#' $D/AndroidManifest.xml
cat android/app/src/main/kotlin/de/uekala/kassensturz/kassensturz_mobile/MainActivity.kt
flutter build apk --debug --target-platform android-x64
