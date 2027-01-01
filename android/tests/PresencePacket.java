package org.voxleaf.pocket;
import java.security.SecureRandom;
import java.nio.charset.StandardCharsets;

// Test fixture for desktop relay interoperability, using a disposable test key.
public class PresencePacket {
  public static void main(String[] args) throws Exception {
    byte[] nonce = new byte[12];
    new SecureRandom().nextBytes(nonce);
    String data = "{\"title\":\"Leaves\",\"mode\":\"listening\",\"chapter\":\"One\",\"at\":"
        + System.currentTimeMillis() + "}";
    System.out.write(Discord.encrypt(new byte[16], data.getBytes(StandardCharsets.UTF_8), nonce));
    System.out.flush();
  }
}
