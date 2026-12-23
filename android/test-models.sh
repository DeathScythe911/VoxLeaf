cp=deps/json.jar:deps/pdf.jar:deps/jsoup.jar:deps/compress.jar:deps/sherpa.jar:deps/kotlin.jar
java -jar deps/ecj.jar -1.8 -proc:none -classpath "$cp:${ANDROID_JAR:-../sdk/android-35/android.jar}" -d check src/Models.java tests/Unpack.java && java -cp check:$cp org.voxleaf.pocket.Unpack
