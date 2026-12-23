package org.voxleaf.pocket;

import com.k2fsa.sherpa.onnx.*;
import java.io.*;
import java.net.*;
import java.security.*;
import java.util.*;
import java.util.function.Consumer;
import org.apache.commons.compress.archivers.tar.*;
import org.apache.commons.compress.compressors.bzip2.*;

class Models {
  static String[] dirs = {"kokoro-en-v0_19", "sherpa-onnx-whisper-tiny.en"};
  static String[] sums = {
    "912804855a04745fa77a30be545b3f9a5d15c4d66db00b88cbcd4921df605ac7",
    "2bd6cf965c8bb3e068ef9fa2191387ee63a9dfa2a4e37582a8109641c20005dd"
  };
  static int[] sizes = {319625534, 118071777};

  static void erase(File f) {
    File[] children = f.listFiles();
    if (children != null) for (File child : children) erase(child);
    f.delete();
  }

  static void install(File root, int n, Consumer<String> status) throws Exception {
    File dest = new File(root, dirs[n]),
        stage = new File(root, "install-" + n),
        tmp = new File(root, "pack-" + n);
    if (dest.exists()) return;
    if (root.getUsableSpace() < sizes[n] * 2L + 160000000) throw new IOException("Free more space");
    erase(stage);
    stage.mkdirs();
    try {
      URL u =
          new URL(
              "https://github.com/k2-fsa/sherpa-onnx/releases/download/"
                  + (n == 0 ? "tts-models/" : "asr-models/")
                  + dirs[n]
                  + ".tar.bz2");
      MessageDigest md = MessageDigest.getInstance("SHA-256");
      URLConnection c = u.openConnection();
      c.setConnectTimeout(20000);
      c.setReadTimeout(50000);
      byte[] buf = new byte[65536];
      int total = 0, last = -1;
      try (InputStream in = c.getInputStream();
          FileOutputStream out = new FileOutputStream(tmp)) {
        int r;
        while ((r = in.read(buf)) != -1) {
          total += r;
          if (total > sizes[n]) throw new IOException();
          md.update(buf, 0, r);
          out.write(buf, 0, r);
          int percent = (int) (100L * total / sizes[n]);
          if (percent != last) {
            status.accept("Downloading · " + percent + "%");
            last = percent;
          }
        }
      }
      if (!String.format(Locale.US, "%064x", new java.math.BigInteger(1, md.digest()))
          .equals(sums[n])) throw new IOException("Model checksum failed");
      status.accept("Installing on this device…");
      unpack(tmp, stage, n);
      if (!stage.renameTo(dest)) throw new IOException();
    } finally {
      tmp.delete();
      erase(stage);
    }
  }

  static void unpack(File tmp, File stage, int n) throws Exception {
    try (TarArchiveInputStream tar =
        new TarArchiveInputStream(
            new BZip2CompressorInputStream(
                new BufferedInputStream(new FileInputStream(tmp), 131072)))) {
      TarArchiveEntry item;
      byte[] buf = new byte[65536];
      while ((item = tar.getNextTarEntry()) != null) {
        if (!item.isFile()
            || item.isLink()
            || item.isSymbolicLink()
            || !item.getName().startsWith(dirs[n] + "/")) continue;
        String name = item.getName().substring(dirs[n].length() + 1);
        if (n == 1 && !name.endsWith(".int8.onnx") && !name.endsWith("tokens.txt")) continue;
        File output = new File(stage, name);
        if (!output.getCanonicalPath().startsWith(stage.getCanonicalPath() + "/"))
          throw new IOException();
        output.getParentFile().mkdirs();
        try (FileOutputStream out = new FileOutputStream(output)) {
          int r;
          while ((r = tar.read(buf)) != -1) out.write(buf, 0, r);
        }
      }
    }
    if (!new File(stage, n == 0 ? "model.onnx" : "tiny.en-decoder.int8.onnx").isFile())
      throw new IOException();
  }

  static OfflineTts narrator(File root) {
    String k = new File(root, dirs[0]) + "/";
    OfflineTtsConfig config = new OfflineTtsConfig();
    OfflineTtsKokoroModelConfig v = config.getModel().getKokoro();
    v.setModel(k + "model.onnx");
    v.setTokens(k + "tokens.txt");
    v.setVoices(k + "voices.bin");
    v.setDataDir(k + "espeak-ng-data");
    config.getModel().setNumThreads(3);
    return new OfflineTts(null, config);
  }

  static String recognize(File root, float[] samples) {
    String k = new File(root, dirs[1]) + "/tiny.en-";
    OfflineRecognizerConfig c = new OfflineRecognizerConfig();
    OfflineModelConfig m = c.getModelConfig();
    m.setTokens(k + "tokens.txt");
    m.setNumThreads(2);
    m.getWhisper().setEncoder(k + "encoder.int8.onnx");
    m.getWhisper().setDecoder(k + "decoder.int8.onnx");
    OfflineRecognizer r = new OfflineRecognizer(null, c);
    try {
      OfflineStream s = r.createStream();
      try {
        s.acceptWaveform(samples, 16000);
        r.decode(s);
        return r.getResult(s).getText();
      } finally {
        s.release();
      }
    } finally {
      r.release();
    }
  }
}
