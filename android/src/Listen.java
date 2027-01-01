package org.voxleaf.pocket;

import android.app.*;
import android.content.*;
import android.media.*;
import android.media.session.*;
import android.os.*;
import android.speech.tts.*;
import com.k2fsa.sherpa.onnx.OfflineTts;
import java.io.*;
import java.util.*;
import java.util.concurrent.*;
import org.json.*;

public class Listen extends Service {
  static volatile Listen live;
  static volatile String preparing = "";
  static volatile int job;
  static ExecutorService worker = Executors.newSingleThreadExecutor();
  static Handler ui = new Handler(Looper.getMainLooper());
  static OfflineTts ai;
  static TextToSpeech tts;
  static volatile boolean ready;
  static volatile CountDownLatch latch;
  static volatile String key;
  static volatile boolean ok;

  static void init(Context ctx) {
    if (tts != null) return;
    tts =
        new TextToSpeech(
            ctx.getApplicationContext(),
            status ->
                ui.post(
                    () -> {
                      if (status != TextToSpeech.SUCCESS) {
                        tts = null;
                        return;
                      }
                      tts.setOnUtteranceProgressListener(
                          new UtteranceProgressListener() {
                            public void onStart(String id) {}

                            public void onDone(String id) {
                              if (id.equals(key)) {
                                ok = true;
                                latch.countDown();
                              }
                            }

                            public void onError(String id) {
                              if (id.equals(key)) latch.countDown();
                            }
                          });
                      ready = true;
                    }));
  }

  static List<Voice> voices() {
    List<Voice> list = new ArrayList<>();
    if (ready) {
      Set<Voice> all = tts.getVoices();
      if (all != null)
        for (Voice v : all)
          if (!v.isNetworkConnectionRequired()
              && !v.getFeatures().contains(TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED))
            list.add(v);
    }
    list.sort(Comparator.comparing(Voice::getName));
    return list;
  }

  static File file(File root, String id, String voice, int p) throws Exception {
    String hash =
        android.util.Base64.encodeToString(
            java.security.MessageDigest.getInstance("SHA-256").digest(voice.getBytes("UTF-8")), 11);
    return new File(root, id + "/audio/" + hash + "/" + p + ".wav");
  }

  static String cachedDir = "";
  static long cacheSize;

  static void render(File root, String id, String voice, int p, String text) throws Exception {
    File dst = file(root, id, voice, p);
    if (dst.isFile()) return;
    if (!id.equals(cachedDir)) {
      cachedDir = id;
      cacheSize = space(new File(root, id + "/audio"));
    }
    if (root.getUsableSpace() < 250000000 || cacheSize > 1500000000L)
      throw new IOException("Clear prepared audio to free space");
    dst.getParentFile().mkdirs();
    File tmp = new File(dst + ".tmp");
    tmp.delete();
    try {
      if (voice.startsWith("k:")) {
        if (!new File(root, Models.dirs[0]).exists())
          throw new IOException("Install Kokoro in Studio");
        if (ai == null) ai = Models.narrator(root);
        ai.generate(text, Integer.parseInt(voice.substring(2)), 1f).save(tmp.getPath());
      } else {
        Voice selected = null;
        for (Voice v : voices()) if (v.getName().equals(voice.substring(2))) selected = v;
        if (selected == null || tts.setVoice(selected) != 0)
          throw new IOException("Choose an installed voice in Studio");
        latch = new CountDownLatch(1);
        ok = false;
        key = UUID.randomUUID().toString();
        if (tts.synthesizeToFile(text, new Bundle(), tmp, key) != 0
            || !latch.await(60, TimeUnit.SECONDS)
            || !ok) throw new IOException("Voice unavailable. Try another offline voice.");
      }
      if (tmp.length() <= 44 || !tmp.renameTo(dst))
        throw new IOException("Audio generation failed");
      cacheSize += dst.length();
    } finally {
      tmp.delete();
    }
  }

  static long space(File dir) {
    long bytes = 0;
    File[] files = dir.listFiles();
    if (files != null) for (File f : files) bytes += f.isDirectory() ? space(f) : f.length();
    return bytes;
  }

  static JSONArray load(File root, String id) throws Exception {
    return new JSONArray(
        new String(
            Book.read(new FileInputStream(new File(root, id + "/book")), 45000000), "UTF-8"));
  }

  static ArrayList<String> flatten(JSONArray ch) throws Exception {
    ArrayList<String> a = new ArrayList<>();
    for (int i = 0; i < ch.length(); i++) {
      JSONArray parts = ch.getJSONObject(i).getJSONArray("parts");
      for (int j = 0; j < parts.length(); j++) a.add(parts.getString(j));
    }
    return a;
  }

  static void prepare(File root, String id, String voice, int from, int end) {
    int run = ++job;
    preparing = "Starting…";
    worker.execute(
        () -> {
          try {
            List<String> all = flatten(load(root, id));
            if (from < 0 || end > all.size()) throw new IOException();
            class Step implements Runnable {
              int p = from;

              public void run() {
                if (run != job) return;
                if (p >= end) {
                  preparing = "Audio ready";
                  return;
                }
                preparing = "Preparing " + (p - from + 1) + " / " + (end - from);
                try {
                  render(root, id, voice, p, all.get(p));
                  p++;
                  worker.execute(this);
                } catch (Exception | LinkageError e) {
                  if (run == job)
                    preparing =
                        e instanceof IOException ? e.getMessage() : "Could not prepare audio";
                }
              }
            }
            new Step().run();
          } catch (Exception e) {
            preparing = "Could not open book";
          }
        });
  }

  String id = "", voice = "", title = "", status = "";
  ArrayList<String> parts;
  MediaPlayer player;
  MediaSession session;
  SharedPreferences db;
  AudioManager am;
  AudioFocusRequest focus;
  int pos, ms;
  volatile int serial;
  float rate = 1;
  volatile boolean playing;
  long sleep;
  Handler h = new Handler(Looper.getMainLooper());
  PowerManager.WakeLock lock;

  public IBinder onBind(Intent i) {
    return null;
  }

  public void onCreate() {
    db = getSharedPreferences("studio", 0);
    init(this);
    live = this;
    lock =
        getSystemService(PowerManager.class)
            .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "VoxLeaf:reading");
    lock.setReferenceCounted(false);
    am = getSystemService(AudioManager.class);
    focus =
        new AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN)
            .setAudioAttributes(attrs())
            .setOnAudioFocusChangeListener(
                n -> {
                  if (n < 0) pause();
                })
            .build();
    getSystemService(NotificationManager.class)
        .createNotificationChannel(new NotificationChannel("read", "Narration", 2));
    session = new MediaSession(this, "Reader");
    session.setCallback(
        new MediaSession.Callback() {
          public void onPlay() {
            if (!playing) resume();
          }

          public void onPause() {
            pause();
          }

          public void onSeekTo(long n) {
            seek((int) n);
          }

          public void onSkipToNext() {
            move(pos + 1);
          }

          public void onSkipToPrevious() {
            move(Math.max(0, pos - 1));
          }

          public void onStop() {
            stopSelf();
          }
        });
    session.setActive(true);
    if (Build.VERSION.SDK_INT >= 33)
      registerReceiver(
          unplug,
          new IntentFilter(AudioManager.ACTION_AUDIO_BECOMING_NOISY),
          RECEIVER_NOT_EXPORTED);
    else registerReceiver(unplug, new IntentFilter(AudioManager.ACTION_AUDIO_BECOMING_NOISY));
    h.postDelayed(
        new Runnable() {
          public void run() {
            if (playing) {
              Discord.pulse(db, id, title, "listening", "Passage " + (pos + 1));
              save();
              if (sleep > 0 && SystemClock.elapsedRealtime() >= sleep) {
                sleep = 0;
                pause();
              }
            }
            h.postDelayed(this, 2000);
          }
        },
        2000);
  }

  BroadcastReceiver unplug =
      new BroadcastReceiver() {
        public void onReceive(Context c, Intent i) {
          pause();
        }
      };

  AudioAttributes attrs() {
    return new AudioAttributes.Builder()
        .setUsage(AudioAttributes.USAGE_MEDIA)
        .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
        .build();
  }

  void publish() {
    int state = playing ? (player == null ? 6 : 3) : 2;
    session.setPlaybackState(
        new PlaybackState.Builder()
            .setActions(4 | 2 | 512 | 16 | 32 | 256 | 1)
            .setState(state, ms, state == 3 ? rate : 0)
            .build());
    session.setMetadata(
        new MediaMetadata.Builder()
            .putString(MediaMetadata.METADATA_KEY_TITLE, title)
            .putString(MediaMetadata.METADATA_KEY_ARTIST, status)
            .putLong(
                MediaMetadata.METADATA_KEY_DURATION, player == null ? -1 : player.getDuration())
            .build());
    PendingIntent pi =
        PendingIntent.getService(
            this,
            20,
            new Intent(this, Listen.class).setAction("toggle"),
            PendingIntent.FLAG_IMMUTABLE);
    Notification n =
        new Notification.Builder(this, "read")
            .setContentTitle(title)
            .setContentText(status)
            .setSmallIcon(android.R.drawable.ic_media_play)
            .setStyle(
                new Notification.MediaStyle()
                    .setMediaSession(session.getSessionToken())
                    .setShowActionsInCompactView(0))
            .addAction(
                playing ? android.R.drawable.ic_media_pause : android.R.drawable.ic_media_play,
                playing ? "Pause" : "Play",
                pi)
            .setContentIntent(
                PendingIntent.getActivity(
                    this, 21, new Intent(this, Studio.class), PendingIntent.FLAG_IMMUTABLE))
            .build();
    startForeground(43, n);
  }

  void save() {
    if (id.isEmpty()) return;
    if (player != null) ms = player.getCurrentPosition();
    db.edit().putInt(id + "p", pos).putInt(id + "m", ms).apply();
  }

  void drop() {
    serial++;
    if (player != null) {
      player.release();
      player = null;
    }
  }

  void pause() {
    save();
    playing = false;
    drop();
    am.abandonAudioFocusRequest(focus);
    if (lock.isHeld()) lock.release();
    status = "Paused";
    publish();
  }

  void fail(String s) {
    pause();
    status = s;
    publish();
  }

  void seek(int n) {
    if (player != null) {
      ms = Math.max(0, Math.min(n, player.getDuration()));
      player.seekTo(ms, MediaPlayer.SEEK_CLOSEST);
      publish();
    }
  }

  void move(int n) {
    if (parts != null && n >= 0 && n < parts.size()) {
      drop();
      pos = n;
      ms = 0;
      resume();
    }
  }

  void resume() {
    if (id.isEmpty()) return;
    drop();
    save();
    playing = true;
    status = "Preparing passage " + (pos + 1);
    publish();
    if (am.requestAudioFocus(focus) != AudioManager.AUDIOFOCUS_REQUEST_GRANTED) {
      fail("Audio focus unavailable");
      return;
    }
    lock.acquire(180000);
    int ticket = serial, p = pos;
    String book = id, v = voice;
    File root = getFilesDir();
    ArrayList<String> prior = parts;
    worker.execute(
        () -> {
          try {
            ArrayList<String> all = prior == null ? flatten(load(root, book)) : prior;
            render(root, book, v, p, all.get(p));
            File f = file(root, book, v, p);
            h.post(
                () -> {
                  if (serial != ticket) return;
                  parts = all;
                  try {
                    MediaPlayer a = new MediaPlayer();
                    a.setAudioAttributes(attrs());
                    a.setWakeMode(this, PowerManager.PARTIAL_WAKE_LOCK);
                    a.setOnErrorListener(
                        (x, y, z) -> {
                          if (ticket == serial) {
                            drop();
                            fail("Cannot play this audio");
                          }
                          return true;
                        });
                    a.setOnCompletionListener(
                        x -> {
                          if (ticket != serial) return;
                          drop();
                          ms = 0;
                          if (pos + 1 < all.size()) {
                            pos++;
                            resume();
                          } else {
                            pos = 0;
                            pause();
                            status = "Book finished";
                            publish();
                          }
                        });
                    a.setDataSource(f.getPath());
                    a.prepare();
                    player = a;
                    if (ms > 0)
                      a.seekTo(Math.min(ms, a.getDuration() - 1), MediaPlayer.SEEK_CLOSEST);
                    a.setPlaybackParams(new PlaybackParams().setSpeed(rate));
                    a.start();
                    status = "Playing";
                    publish();
                    if (p + 1 < all.size())
                      worker.execute(
                          () -> {
                            try {
                              if (ticket == serial) render(root, book, v, p + 1, all.get(p + 1));
                            } catch (Exception | LinkageError ignored) {
                            }
                          });
                  } catch (Exception e) {
                    drop();
                    fail("Playback failed. Try another voice.");
                  }
                });
          } catch (Exception | LinkageError e) {
            h.post(
                () -> {
                  if (ticket == serial)
                    fail(
                        e instanceof IOException && e.getMessage() != null
                            ? e.getMessage()
                            : "Narration failed. Check voice and storage.");
                });
          }
        });
  }

  public int onStartCommand(Intent i, int flags, int start) {
    if ("toggle".equals(i.getAction())) {
      if (id.isEmpty()) stopSelf();
      else if (playing) pause();
      else resume();
      return START_NOT_STICKY;
    }
    save();
    drop();
    String target = i.getStringExtra("id");
    if (!target.equals(id)) {
      parts = null;
      sleep = 0;
    }
    id = target;
    title = i.getStringExtra("title");
    voice = i.getStringExtra("voice");
    rate = i.getFloatExtra("rate", 1);
    pos = i.getIntExtra("pos", 0);
    ms = i.getIntExtra("ms", 0);
    resume();
    return START_NOT_STICKY;
  }

  public void onDestroy() {
    live = null;
    save();
    drop();
    unregisterReceiver(unplug);
    am.abandonAudioFocusRequest(focus);
    if (lock.isHeld()) lock.release();
    h.removeCallbacksAndMessages(null);
    session.release();
    super.onDestroy();
  }
}
