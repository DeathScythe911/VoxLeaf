package org.voxleaf.pocket;

import android.app.*;
import android.content.*;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.graphics.*;
import android.media.*;
import android.net.Uri;
import android.os.*;
import android.provider.OpenableColumns;
import android.speech.tts.Voice;
import android.view.*;
import android.webkit.*;
import java.io.*;
import java.net.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.zip.*;
import org.json.*;

public class Studio extends Activity {
  // This host is resolved only by our asset handler, never through DNS.
  static final String HOME = "https://voxleaf.invalid/index.html";
  WebView web;
  SharedPreferences db;
  File root;
  static ExecutorService io = Executors.newSingleThreadExecutor();
  static volatile String download = "";
  volatile boolean listening;

  public void onCreate(Bundle b) {
    super.onCreate(b);
    root = getFilesDir();
    db = getSharedPreferences("studio", 0);
    Listen.init(this);
    com.tom_roush.pdfbox.android.PDFBoxResourceLoader.init(getApplicationContext());
    web = new WebView(this);
    web.setBackgroundColor(0xff160e22);
    web.setOnApplyWindowInsetsListener(
        (v, w) -> {
          v.setPadding(
              w.getSystemWindowInsetLeft(),
              w.getSystemWindowInsetTop(),
              w.getSystemWindowInsetRight(),
              w.getSystemWindowInsetBottom());
          return w.consumeSystemWindowInsets();
        });
    web.getSettings().setCacheMode(WebSettings.LOAD_NO_CACHE);
    web.getSettings().setJavaScriptEnabled(true);
    web.getSettings().setAllowFileAccess(false);
    web.getSettings().setAllowContentAccess(false);
    web.getSettings().setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
    web.addJavascriptInterface(new Bridge(), "Phone");
    web.setWebViewClient(
        new WebViewClient() {
          @Override
          public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
            return !r.isForMainFrame() || !HOME.equals(r.getUrl().toString());
          }

          @Override
          public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
            String u = r.getUrl().toString();
            try {
              if (r.isForMainFrame() && HOME.equals(u)) {
                return asset("index.html", "text/html");
              }
              if (!r.isForMainFrame()) {
                switch (u) {
                  case "https://voxleaf.invalid/app.js":
                    return asset("app.js", "application/javascript");
                  case "https://voxleaf.invalid/app.css":
                    return asset("app.css", "text/css");
                  case "https://voxleaf.invalid/logo.svg":
                    return asset("logo.svg", "image/svg+xml");
                }
              }
              if (u.matches("https://voxleaf.invalid/g/[0-9]{1,7}")
                  && "true".equals(db.getString("uicovers", "false"))) {
                String id = r.getUrl().getLastPathSegment();
                File file = new File(getCacheDir(), "art" + id);
                if (!file.exists()) {
                  URLConnection conn =
                      new URL(
                              "https://www.gutenberg.org/cache/epub/"
                                  + id
                                  + "/pg"
                                  + id
                                  + ".cover.medium.jpg")
                          .openConnection();
                  conn.setConnectTimeout(5000);
                  conn.setReadTimeout(8000);
                  byte[] bytes = Book.read(conn.getInputStream(), 500000);
                  if (bytes.length < 4 || bytes[0] != (byte) 255 || bytes[1] != (byte) 216)
                    throw new IOException();
                  File temp = File.createTempFile("pic", "tmp", getCacheDir());
                  try (FileOutputStream dest = new FileOutputStream(temp)) {
                    dest.write(bytes);
                  }
                  if (!temp.renameTo(file)) temp.delete();
                }
                return new WebResourceResponse("image/jpeg", null, new FileInputStream(file));
              }
              if (u.matches("https://voxleaf.invalid/[a-f0-9]{32}"))
                return new WebResourceResponse(
                    "image/jpeg",
                    null,
                    new FileInputStream(
                        new File(root, r.getUrl().getLastPathSegment() + "/cover")));
            } catch (Exception ignored) {
            }
            // A null stream is an invalid WebView response. Never fall back to the network.
            return new WebResourceResponse(
                "text/plain",
                "UTF-8",
                404,
                "Not Found",
                Collections.emptyMap(),
                new ByteArrayInputStream(
                    "Missing local resource".getBytes(java.nio.charset.StandardCharsets.UTF_8)));
          }

          private WebResourceResponse asset(String file, String mime) throws IOException {
            return new WebResourceResponse(
                mime,
                "UTF-8",
                200,
                "OK",
                Collections.singletonMap("Cache-Control", "no-store"),
                getAssets().open(file));
          }

          @Override
          public void onPageFinished(WebView v, String url) {
            if (HOME.equals(url) && !isFinishing() && !isDestroyed()) {
              v.evaluateJavascript(
                  "Boolean(document.querySelector('nav button'))",
                  result -> {
                    if (!"true".equals(result) && !isFinishing() && !isDestroyed()) {
                      new AlertDialog.Builder(Studio.this)
                          .setTitle("VoxLeaf could not start")
                          .setMessage(
                              "The built-in reader did not load. Retry or update Android System"
                                  + " WebView. Your books are still saved.")
                          .setPositiveButton("Retry", (dialog, which) -> v.loadUrl(HOME))
                          .setNegativeButton("Close", (dialog, which) -> finish())
                          .show();
                    }
                  });
            }
          }
        });
    setContentView(web);
    web.loadUrl(HOME);
  }

  public void onBackPressed() {
    web.evaluateJavascript(
        "back()",
        x -> {
          if (!"true".equals(x)) moveTaskToBack(true);
        });
  }

  public void onStop() {
    listening = false;
    super.onStop();
  }

  public void onDestroy() {
    web.destroy();
    super.onDestroy();
  }

  void send(String name, Object v) {
    runOnUiThread(
        () -> {
          if (!isDestroyed())
            web.evaluateJavascript(
                "receive("
                    + JSONObject.quote(name)
                    + ","
                    + JSONObject.quote(String.valueOf(v))
                    + ")",
                null);
        });
  }

  void msg(String s) {
    send("msg", s);
  }

  void pick() {
    Intent i =
        new Intent(Intent.ACTION_OPEN_DOCUMENT)
            .addCategory(Intent.CATEGORY_OPENABLE)
            .setType("*/*");
    startActivityForResult(i, 7);
  }

  public void onActivityResult(int n, int r, Intent data) {
    super.onActivityResult(n, r, data);
    if (n != 7 || r != RESULT_OK || data == null) return;
    Uri uri = data.getData();
    if (uri == null || !"content".equals(uri.getScheme())) return;
    io.execute(
        () -> {
          try {
            String name = "";
            try (Cursor c =
                getContentResolver()
                    .query(uri, new String[] {OpenableColumns.DISPLAY_NAME}, null, null, null)) {
              if (c != null && c.moveToFirst()) name = c.getString(0);
            }
            ingest(getContentResolver().openInputStream(uri), name);
          } catch (Exception e) {
            msg("Could not open that document.");
          }
        });
  }

  void ingest(InputStream in, String name) {
    msg("Adding book…");
    File tmp = new File(getCacheDir(), "input"), stage = new File(root, "staging");
    try {
      Models.erase(stage);
      stage.mkdirs();
      java.security.MessageDigest digest = java.security.MessageDigest.getInstance("SHA-256");
      try (InputStream source = in;
          FileOutputStream out = new FileOutputStream(tmp)) {
        int n, total = 0;
        byte[] buf = new byte[65536];
        while ((n = source.read(buf)) != -1) {
          total += n;
          if (total > 80000000) throw new IOException();
          digest.update(buf, 0, n);
          out.write(buf, 0, n);
        }
      }
      String id =
          String.format(Locale.US, "%064x", new java.math.BigInteger(1, digest.digest()))
              .substring(0, 32);
      File dest = new File(root, id);
      if (dest.exists()) {
        send("added", id);
        return;
      }
      Book b = new Book();
      b.parse(tmp, name);
      boolean cover = false;
      if (b.cover != null)
        try {
          BitmapFactory.Options o = new BitmapFactory.Options();
          o.inJustDecodeBounds = true;
          BitmapFactory.decodeByteArray(b.cover, 0, b.cover.length, o);
          o.inJustDecodeBounds = false;
          o.inSampleSize = 1;
          while (Math.max(o.outHeight, o.outWidth) / o.inSampleSize > 650) o.inSampleSize *= 2;
          Bitmap pic = BitmapFactory.decodeByteArray(b.cover, 0, b.cover.length, o);
          if (pic != null)
            try (FileOutputStream out = new FileOutputStream(new File(stage, "cover"))) {
              cover = pic.compress(Bitmap.CompressFormat.JPEG, 88, out);
              pic.recycle();
            }
        } catch (Exception ignored) {
        }
      try (FileOutputStream out = new FileOutputStream(new File(stage, "book"))) {
        out.write(b.chapters.toString().getBytes("UTF-8"));
      }
      JSONObject meta =
          new JSONObject()
              .put("id", id)
              .put("title", b.title)
              .put("author", b.author)
              .put("art", cover)
              .put("date", System.currentTimeMillis())
              .put("count", b.chapters.length());
      if (!stage.renameTo(dest)) throw new IOException();
      db.edit().putString("meta" + id, meta.toString()).apply();
      send("added", id);
    } catch (Exception | OutOfMemoryError e) {
      msg("Import failed. Choose a readable EPUB, text PDF, DOCX, TXT or MD under 80 MB.");
    } finally {
      tmp.delete();
      Models.erase(stage);
    }
  }

  void catalog(String query) {
    try (BufferedReader r =
        new BufferedReader(
            new InputStreamReader(new GZIPInputStream(getAssets().open("catalog.bin")), "UTF-8"))) {
      JSONArray a = new JSONArray();
      String line;
      while ((line = r.readLine()) != null && a.length() < 50) {
        String[] f = line.split("\t");
        if (f.length < 4 || !f[0].matches("[0-9]+")) continue;
        if ((f[1] + " " + f[2]).toLowerCase(Locale.ROOT).contains(query.toLowerCase(Locale.ROOT)))
          a.put(new JSONArray().put(f[0]).put(f[1]).put(f[2]).put(f[3]));
      }
      send("catalog", a);
    } catch (Exception e) {
      msg("Catalogue unavailable");
    }
  }

  public void onTrimMemory(int level) {
    super.onTrimMemory(level);
    if (level >= TRIM_MEMORY_RUNNING_LOW)
      Listen.worker.execute(
          () -> {
            if (Listen.ai != null) {
              Listen.ai.release();
              Listen.ai = null;
            }
          });
  }

  void record() {
    if (checkSelfPermission("android.permission.RECORD_AUDIO")
        != PackageManager.PERMISSION_GRANTED) {
      requestPermissions(new String[] {"android.permission.RECORD_AUDIO"}, 4);
      return;
    }
    if (listening) return;
    listening = true;
    if (Listen.live != null && Listen.live.playing) Listen.live.pause();
    new Thread(
            () -> {
              AudioRecord rec = null;
              try {
                rec =
                    new AudioRecord(
                        6,
                        16000,
                        16,
                        2,
                        Math.max(32000, AudioRecord.getMinBufferSize(16000, 16, 2)));
                short[] pcm = new short[80000];
                rec.startRecording();
                msg("Listening for 5 seconds…");
                int p = 0;
                while (listening && p < pcm.length) {
                  int n = rec.read(pcm, p, Math.min(1600, pcm.length - p));
                  if (n <= 0) throw new IOException();
                  p += n;
                }
                rec.stop();
                if (!listening) return;
                float[] x = new float[p];
                for (int i = 0; i < p; i++) x[i] = pcm[i] / 32768f;
                msg("Recognizing…");
                send("command", Models.recognize(root, x));
              } catch (Exception | LinkageError e) {
                msg("Microphone or Whisper unavailable");
              } finally {
                if (rec != null) rec.release();
                listening = false;
              }
            })
        .start();
  }

  public void onRequestPermissionsResult(int n, String[] p, int[] g) {
    if (n == 4 && g.length > 0 && g[0] == 0) record();
    else msg("Microphone permission required for commands");
  }

  class Bridge {
    @JavascriptInterface
    public String get(String k) {
      return db.getString("ui" + k, "");
    }

    @JavascriptInterface
    public void set(String k, String v) {
      if (k.length() < 80 && v.length() < 200000) db.edit().putString("ui" + k, v).apply();
    }

    @JavascriptInterface
    public void reading(String id, String title, String chapter) {
      if (Listen.live == null || !Listen.live.playing)
        Discord.pulse(db, id, title, "reading", chapter);
    }

    @JavascriptInterface
    public String books() {
      JSONArray a = new JSONArray();
      for (Map.Entry<String, ?> e : db.getAll().entrySet())
        if (e.getKey().startsWith("meta"))
          try {
            a.put(new JSONObject((String) e.getValue()));
          } catch (Exception ignored) {
          }
      return a.toString();
    }

    @JavascriptInterface
    public String models() {
      return new JSONArray()
          .put(new File(root, Models.dirs[0]).isDirectory())
          .put(new File(root, Models.dirs[1]).isDirectory())
          .toString();
    }

    @JavascriptInterface
    public String voices() {
      JSONArray a = new JSONArray();
      for (Voice v : Listen.voices()) a.put(v.getName());
      return a.toString();
    }

    @JavascriptInterface
    public void action(String cmd, String id, int n, String s) {
      if (id == null || !id.matches("[0-9a-f]{32}") || !db.contains("meta" + id)) id = "";
      final String book = id;
      runOnUiThread(() -> dispatch(cmd, book, n, s));
    }
  }

  void dispatch(String cmd, String id, int n, String s) {
    Listen l = Listen.live;
    boolean active = l != null && l.id.equals(id);
    switch (cmd) {
      case "import":
        pick();
        return;
      case "pair":
        stopService(new Intent(this, Listen.class));
        startActivity(new Intent(this, Pocket.class));
        return;
      case "fullscreen":
        getWindow().getDecorView().setSystemUiVisibility(n == 1 ? 5894 : 0);
        return;
      case "install":
        if (n < 0 || n > 1 || !download.isEmpty()) return;
        download = "Connecting…";
        io.execute(
            () -> {
              try {
                Models.install(root, n, x -> download = x);
                send("installed", n);
              } catch (Exception e) {
                msg("Model install failed. Check connection and free space, then retry.");
              } finally {
                download = "";
              }
            });
        return;
      case "catalog":
        io.execute(() -> catalog(s));
        return;
      case "source":
        try {
          startActivity(
              new Intent(
                  Intent.ACTION_VIEW,
                  Uri.parse("https://openlibrary.org/search?q=" + Uri.encode(s))));
        } catch (Exception e) {
          msg("No browser available");
        }
        return;
      case "fetch":
        if (s.matches("[0-9]{1,7}")) {
          msg("Getting EPUB…");
          io.execute(
              () -> {
                try {
                  URLConnection c =
                      new URL(
                              "https://www.gutenberg.org/cache/epub/"
                                  + s
                                  + "/pg"
                                  + s
                                  + "-images.epub")
                          .openConnection();
                  c.setConnectTimeout(15000);
                  c.setReadTimeout(30000);
                  ingest(c.getInputStream(), s + ".epub");
                } catch (Exception e) {
                  msg("Gutenberg download unavailable");
                }
              });
        }
        return;
      case "cancel":
        Listen.job++;
        Listen.preparing = "Cancelled";
        return;
      case "state":
        try {
          if (active && l.player != null) l.ms = l.player.getCurrentPosition();
          send(
              "state",
              new JSONObject()
                  .put("id", id)
                  .put("p", active ? l.pos : db.getInt(id + "p", 0))
                  .put("m", active ? l.ms : db.getInt(id + "m", 0))
                  .put("dur", active && l.player != null ? l.player.getDuration() : 0)
                  .put("on", active && l.playing)
                  .put("status", active ? l.status : "Ready")
                  .put("download", download)
                  .put("prep", Listen.preparing)
                  .put("sleep", active ? Math.max(0, l.sleep - SystemClock.elapsedRealtime()) : 0));
        } catch (Exception ignored) {
        }
        return;
    }
    if (id.isEmpty()) return;
    try {
      switch (cmd) {
        case "open":
          io.execute(
              () -> {
                try {
                  send(
                      "opened",
                      new JSONObject()
                          .put("id", id)
                          .put("chapters", Listen.load(root, id))
                          .put("p", db.getInt(id + "p", 0))
                          .put("m", db.getInt(id + "m", 0)));
                } catch (Exception e) {
                  msg("Cannot read this book");
                }
              });
          break;
        case "mic":
          record();
          break;
        case "pause":
          if (active) l.pause();
          break;
        case "sleep":
          if (active) l.sleep = n == 0 ? 0 : SystemClock.elapsedRealtime() + 60000L * n;
          else msg("Start narration first");
          break;
        case "seek":
          if (active) l.seek(n);
          break;
        case "position":
          if (active) {
            l.pause();
            l.pos = n;
            l.ms = Integer.parseInt(s);
            l.save();
          } else db.edit().putInt(id + "p", n).putInt(id + "m", Integer.parseInt(s)).apply();
          break;
        case "play":
          stopService(new Intent(this, Playback.class));
          JSONObject o = new JSONObject(s);
          startForegroundService(
              new Intent(this, Listen.class)
                  .putExtra("id", id)
                  .putExtra("pos", n)
                  .putExtra("ms", o.getInt("ms"))
                  .putExtra("voice", o.getString("voice"))
                  .putExtra("rate", (float) o.getDouble("rate"))
                  .putExtra("title", o.getString("title")));
          break;
        case "prepare":
          JSONObject q = new JSONObject(s);
          Listen.prepare(root, id, q.getString("voice"), n, q.getInt("end"));
          break;
        case "delete":
        case "clear":
          if (active) {
            l.pause();
            l.id = "";
            stopService(new Intent(this, Listen.class));
          }
          Listen.job++;
          Listen.preparing = "";
          Listen.worker.execute(
              () -> {
                Models.erase(new File(root, id + (cmd.equals("clear") ? "/audio" : "")));
                Listen.cachedDir = "";
                if (cmd.equals("delete"))
                  db.edit()
                      .remove("meta" + id)
                      .remove(id + "p")
                      .remove(id + "m")
                      .remove("ui" + id)
                      .apply();
                send("removed", cmd);
              });
          break;
      }
    } catch (Exception e) {
      msg("Could not complete action");
    }
  }
}
