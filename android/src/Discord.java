package org.voxleaf.pocket;

import android.content.SharedPreferences;
import java.net.*;
import java.security.SecureRandom;
import java.util.concurrent.Executors;
import java.util.concurrent.Executor;
import javax.crypto.Cipher;
import javax.crypto.spec.*;
import org.json.JSONObject;
import static java.nio.charset.StandardCharsets.UTF_8;

/** One-way LAN heartbeat. Never contacts Discord or reads the book body. */
final class Discord {
    private static final Executor sender = Executors.newSingleThreadExecutor();
    private static final SecureRandom random = new SecureRandom();
    private static long last;
    private static String previous = "";

    static String pref(SharedPreferences db, String name) {
        return db.getString("uidc" + name, "").replace("\"", "");
    }

    static byte[] encrypt(byte[] key, byte[] data, byte[] nonce) throws Exception {
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.ENCRYPT_MODE, new SecretKeySpec(key, "AES"), new GCMParameterSpec(128, nonce));
        byte[] result = new byte[12 + cipher.getOutputSize(data.length)];
        System.arraycopy(nonce, 0, result, 0, 12);
        cipher.doFinal(data, 0, data.length, result, 12);
        return result;
    }

    static synchronized void pulse(SharedPreferences db, String id, String title, String mode, String chapter) {
        if (!"true".equals(pref(db, "On")) || "true".equals(pref(db, "Hide"+id))) return;
        String host = pref(db, "Host"), code = pref(db, "Key");
        if (!host.matches("[0-9]{1,3}(\\.[0-9]{1,3}){3}") || !code.matches("[a-fA-F0-9]{32}")) return;
        long now = System.currentTimeMillis();
        String current = id + mode + chapter;
        if (now-last < 3000 && current.equals(previous)) return;
        previous = current;
        last = now;
        sender.execute(() -> {
            try (DatagramSocket socket = new DatagramSocket()) {
                InetAddress ip = InetAddress.getByName(host);
                if (!ip.isSiteLocalAddress()) return;
                byte[] key = new byte[16], nonce = new byte[12];
                for (int i=0; i<16; i++) key[i]=(byte)Integer.parseInt(code.substring(i*2, i*2+2),16);
                random.nextBytes(nonce);
                JSONObject message = new JSONObject().put("at",now).put("mode",mode)
                    .put("title",title.substring(0,Math.min(120,title.length())))
                    .put("chapter",chapter.substring(0,Math.min(90,chapter.length())));
                byte[] data = encrypt(key, message.toString().getBytes(UTF_8), nonce);
                socket.send(new DatagramPacket(data, data.length, ip, 18766));
            } catch (Exception ignored) { /* Offline playback always takes priority. */ }
        });
    }
}
