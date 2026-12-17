import java.io.File;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.time.Instant;
import java.time.LocalDate;
import java.util.Arrays;
public final class KiwiApiProbe {
  public static void main(String[] args) throws Exception {
    String os = android.os.Build.VERSION.RELEASE;
    String abi = android.os.Build.SUPPORTED_ABIS[0];
    System.out.println("Android " + os + ", API " + android.os.Build.VERSION.SDK_INT + ", " + abi);
    long ms = Duration.ofDays(Long.parseLong(args[0])).toMillis();
    LocalDate date = LocalDate.of(2024,2,29).plusDays(1);
    Instant time = Instant.ofEpochMilli(ms);
    Path path = new File(args[1]).toPath();
    String result = String.join(" ", Arrays.asList(date.toString(),time.toString(),String.valueOf(Short.toUnsignedInt((short)-1))));
    Files.write(path, Arrays.asList(result));
    String read = Files.readAllLines(path).get(0);
    if (!read.equals("2024-03-01 1970-01-08T00:00:00Z 65535")) throw new AssertionError(read);
    Files.delete(path);
    System.out.println("PASS " + read);
  }
}
