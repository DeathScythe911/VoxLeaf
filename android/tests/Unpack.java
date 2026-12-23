package org.voxleaf.pocket;

import java.io.*;

public class Unpack {
  public static void main(String[] args) throws Exception {
    for (int i = 1; i >= 0; i--) {
      File d = new File("check/pack" + i);
      d.mkdirs();
      Models.unpack(new File("deps/" + (i == 0 ? "kokoro" : "whisper") + ".tar.bz2"), d, i);
      System.out.println(java.util.Arrays.toString(d.list()));
    }
  }
}
