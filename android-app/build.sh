#!/usr/bin/env bash
# Builds and v1-signs TolinoDisplay.apk for Android 4.4.2 (API 19).
# Usage:
#   HA_BASE_URL="http://homeassistant.local:8123" ./build.sh
set -euo pipefail

APP_DIR="$(cd "$(dirname "$0")" && pwd)"
BUILD_DIR="$APP_DIR/build"
ANDROID_JAR="${ANDROID_JAR:-/usr/lib/android-sdk/platforms/android-23/android.jar}"
DX="${DX:-$(find /usr/lib/android-sdk -name dx -type f 2>/dev/null | head -n 1)}"
HA_BASE_URL="${HA_BASE_URL:-http://homeassistant.local:8123}"

rm -rf "$BUILD_DIR" && mkdir -p "$BUILD_DIR/obj" "$BUILD_DIR/src/com/tolino/einkdisplay"

# Inject HA_BASE_URL into a temporary copy of MainActivity.java
sed "s|__HA_BASE_URL__|${HA_BASE_URL%/}|g" \
  "$APP_DIR/src/com/tolino/einkdisplay/MainActivity.java" \
  > "$BUILD_DIR/src/com/tolino/einkdisplay/MainActivity.java"
cp "$APP_DIR/src/com/tolino/einkdisplay/WakeReceiver.java" \
  "$BUILD_DIR/src/com/tolino/einkdisplay/WakeReceiver.java"

javac -source 1.7 -target 1.7 -cp "$ANDROID_JAR" -d "$BUILD_DIR/obj" \
  "$BUILD_DIR/src/com/tolino/einkdisplay/MainActivity.java" \
  "$BUILD_DIR/src/com/tolino/einkdisplay/WakeReceiver.java"

"$DX" --dex --output="$BUILD_DIR/classes.dex" "$BUILD_DIR/obj"
aapt package -f -M "$APP_DIR/AndroidManifest.xml" -I "$ANDROID_JAR" -F "$BUILD_DIR/unsigned.apk"
(cd "$BUILD_DIR" && aapt add unsigned.apk classes.dex)

KEYSTORE="$APP_DIR/debug.keystore"
if [ ! -f "$KEYSTORE" ]; then
  keytool -genkeypair -keystore "$KEYSTORE" -storepass android -alias tolino -keypass android \
    -keyalg RSA -keysize 2048 -validity 10000 -dname "CN=TolinoDisplay,O=DIY,C=DE"
fi

apksigner sign --ks "$KEYSTORE" --ks-pass pass:android --key-pass pass:android \
  --v1-signing-enabled true --v2-signing-enabled false \
  --out "$APP_DIR/TolinoDisplay.apk" "$BUILD_DIR/unsigned.apk"

echo "Built $APP_DIR/TolinoDisplay.apk (HA_BASE_URL=$HA_BASE_URL)"
