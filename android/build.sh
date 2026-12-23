#!/bin/bash
set -eu
cd "$(dirname "$0")"
bash fetch.sh
SDK=${ANDROID_HOME:-${SDK:-$PWD/../sdk}}
bt=${BT:-$SDK/build-tools/35.0.0}
if [ ! -x "$bt/aapt2" ]; then bt="$SDK/android-15";fi
android=${ANDROID_JAR:-$SDK/platforms/android-35/android.jar}
if [ ! -f "$android" ]; then android="$SDK/android-35/android.jar";fi
export PASS="${PASS:?Set your signing key password via PASS}"
KEY=${KEY:-$PWD/voxleaf.jks}
if [ ! -f "$KEY" ];then keytool -genkeypair -keystore "$KEY" -storepass:env PASS -alias voxleaf -dname CN=VoxLeaf -keyalg RSA -keysize 3072 -validity 10000;fi
rm -rf out
mkdir -p out/classes out/lib/arm64-v8a
unzip -p deps/sherpa.aar classes.jar >deps/sherpa.jar
unzip -p deps/pdf.aar classes.jar >deps/pdf.jar
unzip -qo deps/pdf.aar 'assets/*' -d out
cp assets/* out/assets/
unzip -jo deps/sherpa.aar 'jni/arm64-v8a/libonnxruntime.so' 'jni/arm64-v8a/libsherpa-onnx-jni.so' -d out/lib/arm64-v8a
if [ "${EMULATOR:-}" = 1 ]; then mkdir -p out/lib/x86_64; unzip -jo deps/sherpa.aar "jni/x86_64/libonnxruntime.so" "jni/x86_64/libsherpa-onnx-jni.so" -d out/lib/x86_64;fi
libs=(deps/{sherpa,kotlin,jsoup,compress,pdf}.jar)
cp=$(IFS=:; echo "${libs[*]}")
java -jar deps/ecj.jar -source 1.8 -target 1.8 -proc:none -classpath "$android:$cp" -d out/classes src/*.java
"$bt/aapt2" compile --dir res -o out/res.zip
"$bt/aapt2" link -I "$android" --manifest AndroidManifest.xml -A out/assets -o out/base.apk out/res.zip
(cd out/classes && zip -qr ../classes.jar .)
"$bt/d8" --min-api 28 --lib "$android" --output out out/classes.jar "${libs[@]}"
(cd out && zip -qr base.apk classes*.dex lib)
"$bt/zipalign" -f 4 out/base.apk out/aligned.apk
"$bt/apksigner" sign --ks "$KEY" --ks-pass env:PASS --out VoxLeaf-Android.apk out/aligned.apk
"$bt/apksigner" verify --verbose VoxLeaf-Android.apk
