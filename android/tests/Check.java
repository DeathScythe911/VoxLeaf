package org.voxleaf.pocket;

import java.io.*;
import java.util.zip.*;

public class Check {
  public static void main(String[] args) throws Exception {
    Book t = new Book();
    t.lines("Chapter one\nHello\nChapter two\n" + "A long sentence. ".repeat(300));
    assert t.chapters.length() == 2;
    assert t.chapters.getJSONObject(1).getJSONArray("parts").length() > 6;
    File word = File.createTempFile("vox", ".docx");
    try (ZipOutputStream z = new ZipOutputStream(new FileOutputStream(word))) {
      z.putNextEntry(new ZipEntry("word/document.xml"));
      z.write("<w:document><w:p><w:r><w:t>A sample.</w:t></w:r></w:p></w:document>".getBytes());
    }
    t = new Book();
    t.parse(word, "test.docx");
    assert t.length > 0;
    word.delete();
    for (String file : args) {
      t = new Book();
      t.parse(new File(file), file);
      System.out.println(
          t.title
              + " / "
              + t.author
              + " chapters "
              + t.chapters.length()
              + " length "
              + t.length
              + " cover "
              + (t.cover != null));
      for (int i = 0; i < Math.min(6, t.chapters.length()); i++)
        System.out.println(t.chapters.getJSONObject(i).getString("name"));
      assert t.length > 10000 && t.chapters.length() > 2 && t.cover != null;
      try (FileWriter w = new FileWriter("testbook.json")) {
        w.write(t.chapters.toString());
      }
    }
    System.out.println("OK");
  }
}
