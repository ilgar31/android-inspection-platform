import java.nio.file.*;
import java.security.*;
import java.util.*;

/** Local development signing only. No secret command arguments or diagnostic output. */
class BootstrapSigner {
    public static void main(String[] args) throws Exception {
        if (args[0].equals("initialize")) {
            Path directory = Path.of(args[1]);
            Path passwordFile = directory.resolve("password.txt");
            Path keystore = directory.resolve("release.p12");
            Path pin = directory.resolve("certificate.sha256");
            if (!Files.exists(keystore)) {
                if (Files.exists(passwordFile) || Files.exists(pin)) throw new SecurityException("INCOMPLETE_IDENTITY");
                byte[] secret = new byte[32]; new SecureRandom().nextBytes(secret);
                Files.writeString(passwordFile, HexFormat.of().formatHex(secret), StandardOpenOption.CREATE_NEW);
                Arrays.fill(secret, (byte)0);
                String keytool = Path.of(System.getProperty("java.home"), "bin", "keytool.exe").toString();
                Process process = new ProcessBuilder(keytool, "-genkeypair", "-noprompt", "-alias", "inspection-development",
                    "-keyalg", "RSA", "-keysize", "2048", "-sigalg", "SHA256withRSA", "-validity", "3650",
                    "-dname", "CN=Inspection R2 DEVELOPMENT ONLY", "-storetype", "PKCS12", "-keystore", keystore.toString(),
                    "-storepass:file", passwordFile.toString(), "-keypass:file", passwordFile.toString())
                    .redirectOutput(ProcessBuilder.Redirect.DISCARD).redirectError(ProcessBuilder.Redirect.DISCARD).start();
                if (!process.waitFor(20, java.util.concurrent.TimeUnit.SECONDS)) { process.destroyForcibly(); throw new SecurityException(); }
                if (process.exitValue() != 0) throw new SecurityException();
                char[] pass = Files.readString(passwordFile).toCharArray();
                try {
                    KeyStore store = KeyStore.getInstance("PKCS12");
                    try (var input = Files.newInputStream(keystore)) { store.load(input, pass); }
                    String fingerprint = HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(store.getCertificate("inspection-development").getEncoded()));
                    Files.writeString(pin, fingerprint, StandardOpenOption.CREATE_NEW);
                } finally { Arrays.fill(pass, '\0'); }
            }
            System.out.print(Files.readString(pin)); return;
        }
        char[] password = Files.readString(Path.of(args[1])).trim().toCharArray();
        try {
            KeyStore store = KeyStore.getInstance("PKCS12");
            try (var input = Files.newInputStream(Path.of(args[0]))) { store.load(input, password); }
            var cert = store.getCertificate("inspection-development");
            String fingerprint = HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(cert.getEncoded()));
            if (args[2].equals("fingerprint")) { System.out.print(fingerprint); return; }
            if (!MessageDigest.isEqual(fingerprint.getBytes(), args[2].getBytes())) throw new SecurityException();
            byte[] data = System.in.readNBytes(4097);
            if (data.length == 0 || data.length > 4096) throw new SecurityException();
            Signature signer = Signature.getInstance("SHA256withRSA");
            signer.initSign((PrivateKey)store.getKey("inspection-development", password));
            signer.update("android-inspection/bootstrap/v1\n".getBytes(java.nio.charset.StandardCharsets.US_ASCII));
            signer.update(data);
            System.out.print(Base64.getEncoder().encodeToString(signer.sign()));
            Arrays.fill(data, (byte)0);
        } finally { Arrays.fill(password, '\0'); }
    }
}
