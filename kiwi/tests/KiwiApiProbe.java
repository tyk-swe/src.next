import android.os.Build;
import android.os.ParcelFileDescriptor;

import java.io.File;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.time.Duration;
import java.time.Instant;
import java.time.LocalDate;
import java.util.List;

/** Run through the same core-library desugaring steps as the browser. */
public final class KiwiApiProbe {
    public static void main(String[] args) throws Exception {
        String os = Build.VERSION.RELEASE;
        String abi = Build.SUPPORTED_ABIS[0];
        System.out.println("Android " + os + ", API " + Build.VERSION.SDK_INT + ", " + abi);
        long ms = Duration.ofDays(Long.parseLong(args[0])).toMillis();
        LocalDate date = LocalDate.of(2024, 2, 29).plusDays(1);
        Instant time = Instant.ofEpochMilli(ms);
        Path path = new File(args[1]).toPath();
        String result = String.join(" ", List.of(
                date.toString(), time.toString(), String.valueOf(Short.toUnsignedInt((short) -1))));
        Files.write(path, List.of(result));
        String read = Files.readAllLines(path).get(0);
        if (!read.equals("2024-03-01 1970-01-08T00:00:00Z 65535")) throw new AssertionError(read);

        // SelectFileDialog uses this operation for a descriptor returned by the picker.
        try (ParcelFileDescriptor file = ParcelFileDescriptor.open(
                path.toFile(), ParcelFileDescriptor.MODE_READ_ONLY)) {
            Path link = Paths.get("/proc/self/fd/" + file.getFd());
            Path resolved = Files.readSymbolicLink(link);
            if (!resolved.toFile().equals(path.toFile().getCanonicalFile())) {
                throw new AssertionError("Unexpected file path " + resolved);
            }
        }
        Files.delete(path);
        System.out.println("PASS " + read + " and file descriptor lookup");
    }
}
