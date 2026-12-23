package org.voxleaf.pocket;

import com.tom_roush.pdfbox.io.MemoryUsageSetting;
import com.tom_roush.pdfbox.pdmodel.PDDocument;
import com.tom_roush.pdfbox.text.PDFTextStripper;
import java.io.*;
import java.net.URI;
import java.util.*;
import java.util.zip.*;
import org.json.*;
import org.jsoup.Jsoup;
import org.jsoup.nodes.*;
import org.jsoup.parser.Parser;

class Book {
  String title, author = "";
  byte[] cover;
  JSONArray chapters = new JSONArray();
  int length, expanded;

  static byte[] read(InputStream stream, int max) throws IOException {
    try (InputStream in = stream;
        ByteArrayOutputStream b = new ByteArrayOutputStream()) {
      byte[] buf = new byte[16384];
      int n;
      while ((n = in.read(buf)) != -1) {
        if (b.size() + n > max) throw new IOException("File too large");
        b.write(buf, 0, n);
      }
      return b.toByteArray();
    }
  }

  byte[] entry(ZipFile z, String name) throws Exception {
    ZipEntry e = z.getEntry(name);
    if (e == null) throw new IOException("Missing document part");
    byte[] b = read(z.getInputStream(e), Math.min(12000000, 96000000 - expanded));
    expanded += b.length;
    return b;
  }

  Document xml(ZipFile z, String name) throws Exception {
    return Jsoup.parse(new String(entry(z, name), "UTF-8"), "", Parser.xmlParser());
  }

  static String path(String base, String href) throws Exception {
    return new URI(null, null, "/" + base, null)
        .resolve(href.replace(" ", "%20"))
        .getPath()
        .substring(1);
  }

  void add(String name, String text) throws Exception {
    if (text.trim().isEmpty()) return;
    length += text.length();
    if (length > 8000000 || chapters.length() >= 4000)
      throw new IOException("Book exceeds reading limit");
    JSONArray parts = new JSONArray();
    StringBuilder p = new StringBuilder();
    for (String line : text.split("\\n+")) {
      line = line.trim().replaceAll("\\s+", " ");
      if (line.isEmpty()) continue;
      if (p.length() + line.length() > 420 && p.length() > 0) {
        parts.put(p.toString());
        p.setLength(0);
      }
      int start = 0;
      while (line.length() - start > 420) {
        int cut = line.lastIndexOf(". ", start + 418);
        if (cut < start + 130) cut = line.lastIndexOf(' ', start + 418);
        if (cut <= start) cut = start + 418;
        if (Character.isHighSurrogate(line.charAt(cut))) cut--;
        parts.put(line.substring(start, cut + 1).trim());
        start = cut + 1;
      }
      if (p.length() > 0) p.append("\n");
      p.append(line.substring(start).trim());
    }
    if (p.length() > 0) parts.put(p.toString());
    if (parts.length() > 0)
      chapters.put(
          new JSONObject()
              .put(
                  "name",
                  name.isEmpty()
                      ? "Chapter " + (chapters.length() + 1)
                      : name.substring(0, Math.min(name.length(), 190)))
              .put("parts", parts));
  }

  void epub(ZipFile z) throws Exception {
    String opf = xml(z, "META-INF/container.xml").selectFirst("rootfile").attr("full-path");
    Document pack = xml(z, opf);
    Element t = pack.selectFirst("dc|title, title"), a = pack.selectFirst("dc|creator, creator");
    if (t != null && !t.text().isEmpty()) title = t.text();
    if (a != null) author = a.text();
    Map<String, String> files = new HashMap<>(), names = new HashMap<>();
    String nav = null, art = null;
    String coverId = pack.select("meta[name=cover]").attr("content");
    for (Element item : pack.select("manifest > item")) {
      String key = item.id(), file = path(opf, item.attr("href")), prop = item.attr("properties");
      files.put(key, file);
      if (prop.contains("cover-image")
          || key.equals(coverId)
          || art == null && file.toLowerCase(Locale.ROOT).matches(".*cover.*\\.(png|jpe?g|webp)"))
        art = file;
      if (prop.matches(".*\\bnav\\b.*") || nav == null && file.endsWith(".ncx")) nav = file;
    }
    if (art != null && z.getEntry(art) != null && z.getEntry(art).getSize() < 5000000)
      cover = entry(z, art);
    if (nav != null)
      try {
        for (Element link : xml(z, nav).select("nav a[href],navPoint > content[src]")) {
          String dest = link.hasAttr("href") ? link.attr("href") : link.attr("src");
          String label =
              link.hasAttr("href") ? link.text() : link.parent().select("navLabel").first().text();
          names.putIfAbsent(path(nav, dest), label);
        }
      } catch (Exception ignored) {
      }
    for (Element ref : pack.select("spine > itemref")) {
      String file = files.get(ref.attr("idref"));
      if (file == null || file.equals(nav)) continue;
      Document d = Jsoup.parse(new String(entry(z, file), "UTF-8"));
      d.select("script,style,nav").remove();
      Element heading = d.selectFirst("h1,h2,h3");
      String name = names.getOrDefault(file, heading == null ? d.title() : heading.text());
      boolean many = d.select("h2").size() > 1;
      if (!many && heading != null && heading.text().equalsIgnoreCase(name)) heading.remove();
      boolean continuation = many && chapters.length() > 0;
      StringBuilder b = new StringBuilder();
      for (Element e : d.select("p,h1,h2,h3,h4,li,pre,blockquote")) {
        if (e.select("p").size() > 0 && !e.tagName().equals("p")) continue;
        if (many && e.tagName().equals("h2") && !e.text().isEmpty()) {
          if (b.length() > 0) {
            int prev = chapters.length() - 1;
            add(name, b.toString());
            b.setLength(0);
            if (continuation && chapters.length() == prev + 2) {
              JSONArray next = chapters.getJSONObject(prev + 1).getJSONArray("parts");
              JSONArray before = chapters.getJSONObject(prev).getJSONArray("parts");
              for (int i = 0; i < next.length(); i++) before.put(next.get(i));
              chapters.remove(prev + 1);
            }
          }
          continuation = false;
          name = e.text().replaceFirst("(?i)^.*?\\b(CHAPTER [IVXLCDM]+[.]?)$", "$1");
          continue;
        }
        b.append(e.text()).append('\n');
      }
      add(name, b.toString().trim().isEmpty() ? d.body().text() : b.toString());
    }
  }

  void lines(String input) throws Exception {
    String name = "";
    StringBuilder b = new StringBuilder();
    for (String s : input.split("\\r?\\n")) {
      if (s.trim()
          .matches("(?i)(chapter|part|book)\\s+.{1,110}|prologue|epilogue|#{1,3} .{1,100}")) {
        add(name, b.toString());
        b.setLength(0);
        name = s.trim().replaceFirst("^#+ ", "");
      } else b.append(s).append('\n');
    }
    add(name, b.toString());
  }

  void parse(File f, String name) throws Exception {
    title = name.replaceFirst("\\.[^.]*$", "");
    String ext = name.toLowerCase(Locale.ROOT);
    if (ext.endsWith(".epub") || ext.endsWith(".docx")) {
      try (ZipFile z = new ZipFile(f)) {
        if (z.size() > 20000) throw new IOException();
        if (ext.endsWith(".epub")) epub(z);
        else {
          StringBuilder b = new StringBuilder();
          for (Element p : xml(z, "word/document.xml").getElementsByTag("w:p")) {
            if (p.select("w|pStyle").attr("w:val").toLowerCase(Locale.ROOT).startsWith("heading"))
              b.append("# ");
            for (Element s : p.getElementsByTag("w:t")) b.append(s.wholeText());
            b.append('\n');
          }
          lines(b.toString());
        }
      }
    } else if (ext.endsWith(".pdf")) {
      try (PDDocument pdf =
          PDDocument.load(
              f,
              MemoryUsageSetting.setupMixed(12000000, 150000000).setTempDir(f.getParentFile()))) {
        if (pdf.getNumberOfPages() > 3000) throw new IOException();
        PDFTextStripper s = new PDFTextStripper();
        for (int i = 1; i <= pdf.getNumberOfPages(); i++) {
          s.setStartPage(i);
          s.setEndPage(i);
          add("Page " + i, s.getText(pdf));
        }
      }
    } else if (ext.matches(".*\\.(txt|md)"))
      lines(new String(read(new FileInputStream(f), 8000000), "UTF-8"));
    else throw new IOException("Unsupported format");
    if (chapters.length() == 0) throw new IOException("No text");
  }
}
