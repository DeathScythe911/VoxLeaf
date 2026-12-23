package org.voxleaf.pocket;

import android.app.*;
import android.content.*;
import android.media.*;
import android.media.session.*;
import android.os.*;
import java.io.File;
import org.json.*;

public class Playback extends Service {
  MediaPlayer player;
  MediaSession session;
  SharedPreferences prefs;
  String id, title;
  int part, count;
  Handler h = new Handler(Looper.getMainLooper());

  public IBinder onBind(Intent i) {
    return null;
  }

  public void onCreate() {
    prefs = getSharedPreferences("reader", 0);
    getSystemService(NotificationManager.class)
        .createNotificationChannel(
            new NotificationChannel("listen", "Audiobook", NotificationManager.IMPORTANCE_LOW));
    session = new MediaSession(this, "VoxLeaf");
    session.setCallback(
        new MediaSession.Callback() {
          public void onPlay() {
            if (player != null) {
              player.start();
              publish();
            }
          }

          public void onPause() {
            if (player != null) {
              player.pause();
              save();
              publish();
            }
          }

          public void onSeekTo(long pos) {
            if (player != null) player.seekTo((int) pos);
          }

          public void onSkipToNext() {
            if (part + 1 < count) load(part + 1, 0);
          }

          public void onSkipToPrevious() {
            load(Math.max(0, part - 1), 0);
          }

          public void onStop() {
            stopSelf();
          }
        });
    session.setActive(true);
    h.postDelayed(
        new Runnable() {
          public void run() {
            save();
            h.postDelayed(this, 2500);
          }
        },
        2500);
  }

  void publish() {
    boolean active = player != null && player.isPlaying();
    session.setPlaybackState(
        new PlaybackState.Builder()
            .setActions(4 | 2 | 512 | 16 | 32 | 256 | 1)
            .setState(
                active ? 3 : 2, player == null ? 0 : player.getCurrentPosition(), active ? 1 : 0)
            .build());
    session.setMetadata(
        new MediaMetadata.Builder()
            .putString(MediaMetadata.METADATA_KEY_TITLE, title)
            .putLong(MediaMetadata.METADATA_KEY_DURATION, player == null ? 0 : player.getDuration())
            .build());
    Intent toggle = new Intent(this, Playback.class).putExtra("book", id).putExtra("part", -1);
    PendingIntent pi =
        PendingIntent.getService(
            this, 0, toggle, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
    Notification n =
        new Notification.Builder(this, "listen")
            .setContentTitle(title)
            .setSmallIcon(android.R.drawable.ic_media_play)
            .setStyle(
                new Notification.MediaStyle()
                    .setMediaSession(session.getSessionToken())
                    .setShowActionsInCompactView(0))
            .addAction(
                active ? android.R.drawable.ic_media_pause : android.R.drawable.ic_media_play,
                active ? "Pause" : "Play",
                pi)
            .setContentIntent(
                PendingIntent.getActivity(
                    this, 1, new Intent(this, Pocket.class), PendingIntent.FLAG_IMMUTABLE))
            .build();
    startForeground(42, n);
  }

  void save() {
    if (player != null && prefs.contains("meta." + id))
      prefs
          .edit()
          .putInt("pos." + id, part)
          .putInt("ms." + id, player.getCurrentPosition())
          .apply();
  }

  void load(int index, int ms) {
    if (player != null) player.release();
    player = new MediaPlayer();
    part = index;
    try {
      player.setAudioAttributes(
          new AudioAttributes.Builder()
              .setUsage(AudioAttributes.USAGE_MEDIA)
              .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
              .build());
      player.setDataSource(new File(getFilesDir(), id + "." + part).getPath());
      player.prepare();
      player.seekTo(ms);
      player.setOnCompletionListener(
          p -> {
            if (part + 1 < count) load(part + 1, 0);
            else {
              p.seekTo(0);
              prefs.edit().putInt("pos." + id, 0).putInt("ms." + id, 0).apply();
              p.release();
              player = null;
              stopSelf();
            }
          });
      player.start();
      publish();
    } catch (Exception e) {
      player.release();
      player = null;
      stopSelf();
    }
  }

  public int onStartCommand(Intent i, int flags, int start) {
    try {
      String target = i.getStringExtra("book");
      int index = i.getIntExtra("part", -1);
      if (target.equals(id) && index == -1 && player != null) {
        if (player.isPlaying()) player.pause();
        else player.start();
        save();
        publish();
        return START_NOT_STICKY;
      }
      save();
      JSONObject m = new JSONObject(prefs.getString("meta." + target, ""));
      if (index == -2) {
        String k = "marks." + target;
        JSONArray a = new JSONArray(prefs.getString(k, "[]"));
        if (a.length() < 100)
          a.put(
              new JSONObject()
                  .put("segment", prefs.getInt("pos." + target, 0))
                  .put("seconds", prefs.getInt("ms." + target, 0) / 1000.0)
                  .put("note", "Pocket " + (a.length() + 1)));
        prefs.edit().putString(k, a.toString()).apply();
        if (player == null) {
          id = target;
          title = "Bookmark";
          publish();
          stopSelf();
        }
        return START_NOT_STICKY;
      }
      id = target;
      title = m.getString("title") + " · " + (1 + m.getInt("chapter"));
      count = m.getInt("count");
      publish();
      load(
          index < 0 ? prefs.getInt("pos." + id, 0) : index,
          index < 0 ? prefs.getInt("ms." + id, 0) : i.getIntExtra("ms", 0));
    } catch (Exception e) {
      stopSelf();
    }
    return START_NOT_STICKY;
  }

  public void onDestroy() {
    h.removeCallbacksAndMessages(null);
    save();
    if (player != null) player.release();
    session.release();
    super.onDestroy();
  }
}
