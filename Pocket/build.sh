#!/bin/bash
set -eu
: "${SDK:=$PWD/sdk}"
tools="$SDK/android-15"
jar="$SDK/android-35/android.jar"
mkdir -p android-build/classes
java -jar "$SDK/ecj.jar" -source 1.8 -target 1.8 -proc:none -classpath "$jar" -d android-build/classes Pocket/*.java
"$tools/aapt2" link -I "$jar" --manifest Pocket/AndroidManifest.xml -o android-build/base.apk
(cd android-build/classes && zip -qr ../classes.jar .)
"$tools/d8" --min-api 28 --lib "$jar" --output android-build android-build/classes.jar
zip -qj -0 android-build/base.apk android-build/classes.dex
"$tools/zipalign" -f 4 android-build/base.apk android-build/aligned.apk
export PASS="${PASS:-$(openssl rand -hex 18)}"
if [ ! -e android-build/pocket.jks ]; then
keytool -genkeypair -keystore android-build/pocket.jks -storepass:env PASS -alias voxleaf -dname CN=VoxLeaf -keyalg RSA -keysize 3072 -validity 10000
fi
"$tools/apksigner" sign --ks android-build/pocket.jks --ks-pass env:PASS --out VoxLeaf-Pocket.apk android-build/aligned.apk
"$tools/apksigner" verify --verbose VoxLeaf-Pocket.apk
