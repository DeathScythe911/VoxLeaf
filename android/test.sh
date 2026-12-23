set -eu
sdk=${SDK:-../sdk}
cp=deps/json.jar:deps/pdf.jar:deps/jsoup.jar:deps/compress.jar:deps/sherpa.jar:deps/kotlin.jar
java -jar deps/ecj.jar -source 11 -target 11 -proc:none -classpath "$cp" -d check tests/Check.java src/Book.java
java -ea -cp check:$cp org.voxleaf.pocket.Check "$@"
