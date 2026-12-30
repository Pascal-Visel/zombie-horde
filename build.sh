#!/bin/sh
# Builds zombie-horde.apk. Needs: blood 0.0.26, Android SDK (ANDROID_HOME) with NDK, zip, a JDK.
set -eu
cd "$(dirname "$0")"
: "${ANDROID_HOME:?set ANDROID_HOME to your Android SDK}"
BT=$(ls -d "$ANDROID_HOME"/build-tools/* | sort -V | tail -1)
JAR=$(ls -d "$ANDROID_HOME"/platforms/android-*/android.jar | sort -V | tail -1)
rm -rf build && mkdir -p build/lib/arm64-v8a
blood pkg fetch
blood build zombie.main --emit cdylib --target android-arm64 -o build/lib/arm64-v8a/libapp.so
NM=$(find "$ANDROID_NDK_HOME" -name llvm-nm | head -1)
"$NM" -D --defined-only build/lib/arm64-v8a/libapp.so | grep -q ' zombie_on_create$'
"$BT/aapt2" link -o build/unaligned.apk --manifest AndroidManifest.xml -I "$JAR"
(cd build && zip -qr unaligned.apk lib)
"$BT/zipalign" -f -p 4 build/unaligned.apk build/aligned.apk
keytool -genkeypair -keystore build/debug.keystore -storepass android -keypass android \
    -alias debug -keyalg RSA -keysize 2048 -validity 10000 -dname CN=Debug
"$BT/apksigner" sign --ks build/debug.keystore --ks-pass pass:android \
    --out zombie-horde.apk build/aligned.apk
echo "built zombie-horde.apk"
