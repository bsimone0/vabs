#!/usr/bin/env bash
# V.A.B.S Android — compila l'app SUL TUO PC (nessun Gradle, nessuna libreria esterna: solo JDK + Android SDK, gratuiti).
# Risultato: ~/.local/share/vabs/android/vabs.apk (firmato con la TUA chiave, creata qui e mai committata).
# Uso:  ./android/build.sh            compila
#       ./android/build.sh install    compila e installa via cavo (adb, debug USB acceso)
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA="${VABS_DATA:-$HOME/.local/share/vabs}/android"
SDK="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-$HOME/Android/Sdk}}"
[ -d "$SDK" ] || { echo "Android SDK non trovato in $SDK (imposta ANDROID_HOME). Servono: build-tools e una platform (android-35 o più recente)."; exit 1; }
BT="$(ls -d "$SDK"/build-tools/* 2>/dev/null | sort -V | tail -1)"
PL="$(ls -d "$SDK"/platforms/android-35 "$SDK"/platforms/android-* 2>/dev/null | head -1)"
[ -n "$BT" ] && [ -f "$PL/android.jar" ] || { echo "Mancano build-tools o platform nell'SDK ($SDK)."; exit 1; }
command -v javac >/dev/null && command -v keytool >/dev/null || { echo "Serve un JDK (javac, keytool)."; exit 1; }
W="$(mktemp -d)"; trap 'rm -rf "$W"' EXIT
mkdir -p "$DATA" "$W/compiled" "$W/classes" "$W/dex"
KS="$DATA/vabs.keystore"; PW="$DATA/vabs.keypass"
if [ ! -f "$KS" ]; then   # chiave di firma PERSONALE: serve per gli aggiornamenti; resta solo sul tuo PC
  umask 077; head -c 24 /dev/urandom | base64 | tr -d '/+=\n' > "$PW"
  keytool -genkeypair -keystore "$KS" -storepass "$(cat "$PW")" -keypass "$(cat "$PW")" -alias vabs -keyalg RSA -keysize 3072 \
    -validity 9125 -dname "CN=V.A.B.S locale" >/dev/null
fi
"$BT/aapt2" compile --dir "$HERE/res" -o "$W/compiled"
"$BT/aapt2" link -o "$W/base.apk" -I "$PL/android.jar" --manifest "$HERE/AndroidManifest.xml" \
  --min-sdk-version 26 --target-sdk-version 35 --version-code 1 --version-name 1.0 "$W"/compiled/*.flat
javac --release 11 -Xlint:-options -cp "$PL/android.jar" -d "$W/classes" $(find "$HERE/src" -name '*.java')
"$BT/d8" --lib "$PL/android.jar" --min-api 26 --output "$W/dex" $(find "$W/classes" -name '*.class')
( cd "$W/dex" && zip -q -u "$W/base.apk" classes.dex )
"$BT/zipalign" -f -p 4 "$W/base.apk" "$W/aligned.apk"
"$BT/apksigner" sign --ks "$KS" --ks-pass "file:$PW" --out "$DATA/vabs.apk" "$W/aligned.apk"
"$BT/apksigner" verify "$DATA/vabs.apk"
echo "OK: $DATA/vabs.apk ($(du -h "$DATA/vabs.apk" | cut -f1))"
if [ "${1:-}" = "install" ]; then
  command -v adb >/dev/null || { echo "adb non trovato (platform-tools)."; exit 1; }
  adb install -r "$DATA/vabs.apk"
fi
