#!/bin/bash
set -eu
cd "$(dirname "$0")"
mkdir -p deps
fetch(){
 if ! echo "$1  deps/$2"|sha256sum -c --status;then
   curl --retry 2 -fLsS "$3" -o "deps/$2.tmp"
   echo "$1  deps/$2.tmp" |sha256sum -c -
   mv "deps/$2.tmp" "deps/$2"
 fi
}
m=https://repo.maven.apache.org/maven2
fetch 97c566b120009c203a2fc8b291f4a9adbc171cf1ccb70f06f6b4e1828c00ce8e ecj.jar "$m/org/eclipse/jdt/ecj/3.38.0/ecj-3.38.0.jar"
fetch 5a629a899888cb2760e245d9d5340858b15591aee7fa13644cf57199ff2829b9 sherpa.aar https://github.com/k2-fsa/sherpa-onnx/releases/download/v1.12.14/sherpa-onnx-1.12.14.aar
fetch 1bcc74e8ce84e2c25eaafde10f1248349cce3062b6e36978cbeec610db1e930a kotlin.jar "$m/org/jetbrains/kotlin/kotlin-stdlib/2.1.20/kotlin-stdlib-2.1.20.jar"
fetch 6aecfd5459728a595601cfa07258d131972ffc39b492eb48bdd596577a2f244a compress.jar "$m/org/apache/commons/commons-compress/1.21/commons-compress-1.21.jar"
fetch f60b33b38e9d7ac93eaaa68a6c70f706bb99036494b2e2add2bfee11d09ac6f5 jsoup.jar "$m/org/jsoup/jsoup/1.17.2/jsoup-1.17.2.jar"
fetch 30277f879cfd571db2a137582c95516a0d4ea6778e945519bc58ca93d57d88c7 pdf.aar "$m/com/tom-roush/pdfbox-android/2.0.27.0/pdfbox-android-2.0.27.0.aar"
fetch 3cf6cd6892e32e2b4c1c39e0f52f5248a2f5b37646fdfbb79a66b46b618414ed json.jar "$m/org/json/json/20240303/json-20240303.jar"
if [ "${TEST_MODELS:-}" = 1 ];then
 fetch 912804855a04745fa77a30be545b3f9a5d15c4d66db00b88cbcd4921df605ac7 kokoro.tar.bz2 https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/kokoro-en-v0_19.tar.bz2
 fetch 2bd6cf965c8bb3e068ef9fa2191387ee63a9dfa2a4e37582a8109641c20005dd whisper.tar.bz2 https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-whisper-tiny.en.tar.bz2
fi
