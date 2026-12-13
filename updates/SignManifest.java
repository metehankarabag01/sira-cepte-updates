import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.KeyStore;
import java.security.PrivateKey;
import java.security.Signature;
import java.util.Arrays;
import java.util.Base64;
import java.util.Properties;

/** Local signing only: arguments contain paths, never passwords. */
class SignManifest {
    public static void main(String[] args) throws Exception {
        if (args.length != 3) throw new IllegalArgumentException("Expected signing-properties, payload and envelope paths.");
        Properties properties = new Properties();
        try (InputStream input = Files.newInputStream(Path.of(args[0]))) { properties.load(input); }
        char[] storePassword = properties.getProperty("storePassword").toCharArray();
        char[] keyPassword = properties.getProperty("keyPassword").toCharArray();
        try {
            KeyStore store = KeyStore.getInstance("JKS");
            try (InputStream input = Files.newInputStream(Path.of(properties.getProperty("storeFile")))) { store.load(input, storePassword); }
            PrivateKey key = (PrivateKey) store.getKey(properties.getProperty("keyAlias"), keyPassword);
            if (key == null || !"RSA".equals(key.getAlgorithm())) throw new IllegalArgumentException("An RSA release signing key is required.");
            byte[] payload = Files.readAllBytes(Path.of(args[1]));
            if (payload.length > 16384) throw new IllegalArgumentException("Manifest exceeds the size limit.");
            Signature signer = Signature.getInstance("SHA256withRSA"); signer.initSign(key); signer.update(payload);
            String envelope = "{\"algorithm\":\"RS256\",\"payload\":\"" + Base64.getEncoder().encodeToString(payload)
                + "\",\"signature\":\"" + Base64.getEncoder().encodeToString(signer.sign()) + "\"}\n";
            Files.writeString(Path.of(args[2]), envelope, StandardCharsets.UTF_8);
        } finally { Arrays.fill(storePassword, '\0'); Arrays.fill(keyPassword, '\0'); properties.clear(); }
    }
}
