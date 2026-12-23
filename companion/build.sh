#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
python3 bundle.py
SDK=${ANDROID_HOME:?Set ANDROID_HOME}
BT=${BUILD_TOOLS:-"$SDK/build-tools/35.0.0"}
PLATFORM=${ANDROID_JAR:-"$SDK/platforms/android-35/android.jar"}
OUT=$(mktemp -d)
trap 'rm -rf "$OUT"' EXIT
mkdir "$OUT/classes" "$OUT/dex" "$OUT/gen"
ZX=${ZXING_JAR:-"$OUT/zxing.jar"}
if [ ! -f "$ZX" ];then
 curl -fsSL https://repo.maven.apache.org/maven2/com/google/zxing/core/3.5.3/core-3.5.3.jar -o "$ZX"
fi
"$BT/aapt2" compile --dir res -o "$OUT/res.zip"
"$BT/aapt2" link -A assets -I "$PLATFORM" --manifest AndroidManifest.xml --java "$OUT/gen" -o "$OUT/base.apk" "$OUT/res.zip"
java -m jdk.compiler/com.sun.tools.javac.Main -encoding UTF-8 -source 8 -target 8 -bootclasspath "$BT/core-lambda-stubs.jar:$PLATFORM" -classpath "$ZX" -d "$OUT/classes" $(find "$OUT/gen" src -name '*.java')
(cd "$OUT/classes" && zip -qr "$OUT/app.jar" .)
"$BT/d8" --release --lib "$PLATFORM" --min-api 28 --output "$OUT/dex" "$OUT/app.jar" "$ZX"
(cd "$OUT/dex" && zip -qj "$OUT/base.apk" classes*.dex)
"$BT/zipalign" -f 4 "$OUT/base.apk" "$OUT/aligned.apk"
KS=${LINK_KEYSTORE:-"$OUT/review.jks"}
if [ ! -e "$KS" ];then
 keytool -genkeypair -alias jarvis -keyalg RSA -keysize 3072 -validity 3650 -dname "CN=Jarvis Review" -storepass android -keystore "$KS"
fi
"$BT/apksigner" sign --ks "$KS" --ks-pass pass:android --out "${APK_OUT:-JARVIS-Link.apk}" "$OUT/aligned.apk"
"$BT/apksigner" verify --verbose "${APK_OUT:-JARVIS-Link.apk}"
