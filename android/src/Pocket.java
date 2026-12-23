package org.voxleaf.pocket;

import android.app.*;
import android.content.*;
import android.os.*;
import android.util.Base64;
import android.view.*;
import android.widget.*;
import java.io.*;
import java.net.*;
import java.security.SecureRandom;
import java.util.*;
import javax.crypto.*;
import javax.crypto.spec.*;
import org.json.*;

public class Pocket extends Activity {
  LinearLayout layout, books;
  TextView status;
  EditText address, key;
  SharedPreferences prefs;
  boolean busy;
  static final int ink = 0xff18352b;

  TextView text(String s, int size) {
    TextView t = new TextView(this);
    t.setText(s);
    t.setTextSize(size);
    t.setTextColor(ink);
    t.setPadding(0, 18, 0, 18);
    layout.addView(t);
    return t;
  }

  void button(LinearLayout parent, String title, Runnable action) {
    Button b = new Button(this);
    b.setText(title);
    b.setTextColor(ink);
    b.setAllCaps(false);
    b.setOnClickListener(v -> action.run());
    parent.addView(b);
  }

  EditText field(String label) {
    EditText e = new EditText(this);
    e.setSingleLine();
    e.setHint(label);
    e.setInputType(0x91);
    layout.addView(e);
    return e;
  }

  public void onCreate(Bundle b) {
    super.onCreate(b);
    prefs = getSharedPreferences("reader", 0);
    ScrollView scroll = new ScrollView(this);
    scroll.setBackgroundColor(0xfff5f8ee);
    layout = new LinearLayout(this);
    layout.setOrientation(1);
    layout.setPadding(42, 120, 42, 145);
    scroll.addView(layout);
    text("voxleaf.   Pocket", 31);
    text(
        "Connect both devices to home Wi-Fi. On desktop open Listening tools → Prepare, export &"
            + " storage → Send to Android.",
        15);
    address = field("Address and port");
    address.setInputType(0x91);
    address.setTransformationMethod(null);
    key = field("Temporary pairing key");
    key.setSaveEnabled(false);
    button(layout, "Receive chapter", () -> transfer(null));
    status = text("Downloads play offline.", 15);
    text("My chapters", 23);
    books = new LinearLayout(this);
    books.setOrientation(1);
    layout.addView(books);
    refresh();
    setContentView(scroll);
  }

  void play(String id, int part, int ms) {
    Intent i = new Intent(this, Playback.class);
    i.putExtra("book", id).putExtra("part", part).putExtra("ms", ms);
    startForegroundService(i);
  }

  void refresh() {
    books.removeAllViews();
    for (String k : prefs.getAll().keySet())
      if (k.startsWith("meta."))
        try {
          String id = k.substring(5);
          JSONObject m = new JSONObject(prefs.getString(k, ""));
          TextView t = new TextView(this);
          t.setText(m.getString("title") + "  ·  Ch " + (1 + m.getInt("chapter")));
          t.setTextSize(19);
          t.setTextColor(ink);
          t.setPadding(0, 44, 0, 12);
          books.addView(t);
          button(books, "Play / pause", () -> play(id, -1, 0));
          button(
              books,
              "Add bookmark",
              () -> {
                play(id, -2, 0);
                books.postDelayed(this::refresh, 350);
              });
          JSONArray a = m.getJSONArray("marks"),
              extra = new JSONArray(prefs.getString("marks." + id, "[]"));
          for (int j = 0; j < extra.length(); j++) a.put(extra.get(j));
          for (int j = 0; j < a.length(); j++) {
            JSONObject mark = a.getJSONObject(j);
            int n = mark.getInt("segment"), ms = (int) (mark.getDouble("seconds") * 1000);
            button(
                books,
                "↳ " + mark.optString("note") + " · passage " + (n + 1) + " · " + ms / 1000 + "s",
                () -> play(id, n, ms));
          }
          button(books, "Send position and phone bookmarks", () -> transfer(id));
          button(
              books,
              "Remove download",
              () ->
                  new AlertDialog.Builder(this)
                      .setMessage("Remove this chapter and local bookmarks?")
                      .setPositiveButton(
                          "Remove",
                          (d, w) -> {
                            stopService(new Intent(this, Playback.class));
                            for (File f : getFilesDir().listFiles())
                              if (f.getName().startsWith(id + ".")) f.delete();
                            prefs
                                .edit()
                                .remove(k)
                                .remove("marks." + id)
                                .remove("pos." + id)
                                .remove("ms." + id)
                                .apply();
                            refresh();
                          })
                      .setNegativeButton("Cancel", null)
                      .show());
        } catch (Exception e) {
          status.setText("Unreadable chapter");
        }
  }

  byte[] exchange(URL u, byte[] secret, JSONObject cmd) throws Exception {
    byte[] nonce = new byte[12];
    new SecureRandom().nextBytes(nonce);
    Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
    SecretKeySpec sk = new SecretKeySpec(secret, "AES");
    c.init(Cipher.ENCRYPT_MODE, sk, new GCMParameterSpec(128, nonce));
    c.updateAAD("request".getBytes("UTF-8"));
    HttpURLConnection h = (HttpURLConnection) u.openConnection(Proxy.NO_PROXY);
    h.setInstanceFollowRedirects(false);
    h.setConnectTimeout(8000);
    h.setReadTimeout(30000);
    h.setDoOutput(true);
    try {
      try (OutputStream os = h.getOutputStream()) {
        os.write(nonce);
        os.write(c.doFinal(cmd.toString().getBytes("UTF-8")));
      }
      if (h.getResponseCode() != 200) throw new IOException();
      int size = h.getContentLength();
      if (size < 28 || size > 24000000) throw new IOException();
      byte[] buf = new byte[size];
      try (DataInputStream in = new DataInputStream(h.getInputStream())) {
        in.readFully(buf);
      }
      c.init(Cipher.DECRYPT_MODE, sk, new GCMParameterSpec(128, buf, 0, 12));
      c.updateAAD(nonce);
      return c.doFinal(buf, 12, size - 12);
    } finally {
      h.disconnect();
    }
  }

  void transfer(String existing) {
    if (busy) return;
    String host = address.getText().toString().trim(), code = key.getText().toString().trim();
    if (!host.matches("[0-9]{1,3}(\\.[0-9]{1,3}){3}:[0-9]{1,5}") || code.length() != 22) {
      status.setText("Check address and key");
      return;
    }
    status.setText("Connecting…");
    busy = true;
    new Thread(
            () -> {
              String result = "Transfer failed. Check the key, firewall and network.";
              try {
                URL u = new URL("http://" + host + "/");
                if (!InetAddress.getByName(u.getHost()).isSiteLocalAddress())
                  throw new IOException();
                byte[] secret =
                    Base64.decode(code, Base64.NO_WRAP | Base64.URL_SAFE | Base64.NO_PADDING);
                JSONObject m =
                    new JSONObject(
                        new String(exchange(u, secret, new JSONObject().put("part", -1)), "UTF-8"));
                String id = m.getString("id") + "_" + m.getInt("chapter");
                int count = m.getInt("count");
                if (!id.matches("[a-zA-Z0-9_-]{2,100}") || count < 1 || count > 10000)
                  throw new IOException();
                if (existing != null) {
                  JSONObject old = new JSONObject(prefs.getString("meta." + existing, ""));
                  if (!existing.equals(id)
                      || !m.getString("variant").equals(old.getString("variant"))
                      || old.getDouble("speed") != m.getDouble("speed")) throw new IOException();
                  exchange(
                      u,
                      secret,
                      new JSONObject()
                          .put("part", -2)
                          .put("segment", prefs.getInt("pos." + id, 0))
                          .put("seconds", prefs.getInt("ms." + id, 0) / 1000.0)
                          .put("marks", new JSONArray(prefs.getString("marks." + id, "[]"))));
                  result = "Sent. Choose Receive phone progress on desktop.";
                } else if (prefs.contains("meta." + id))
                  result = "Chapter already downloaded. Remove it first to replace it.";
                else {
                  long total = 0;
                  for (int j = 0; j < count; j++) {
                    final int n = j + 1;
                    runOnUiThread(() -> status.setText("Receiving passage " + n + " / " + count));
                    byte[] data = exchange(u, secret, new JSONObject().put("part", j));
                    total += data.length;
                    if (total > 536870912) throw new IOException();
                    try (FileOutputStream dest = openFileOutput(id + "." + j, 0)) {
                      dest.write(data);
                    }
                  }
                  prefs
                      .edit()
                      .putString("meta." + id, m.toString())
                      .putInt("pos." + id, Math.min(count - 1, m.optInt("segment")))
                      .putInt("ms." + id, (int) (m.optDouble("seconds", 0) * 1000))
                      .apply();
                  result = "Saved for offline playback.";
                }
              } catch (Exception ignored) {
              }
              final String label = result;
              runOnUiThread(
                  () -> {
                    busy = false;
                    status.setText(label);
                    refresh();
                  });
            })
        .start();
  }
}
