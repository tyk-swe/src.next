// Resolve the packaged Android components on ART without invoking native code.
import android.os.Build;
import java.io.BufferedReader;
import java.io.FileReader;

public final class KiwiClassProbe {
    public static void main(String[] args) throws Exception {
        if (android.os.Process.is64Bit()) throw new AssertionError("Expected 32-bit ART");
        System.out.println("Android " + Build.VERSION.RELEASE + " 32-bit ART");
        int count = 0;
        int failed = 0;
        ClassLoader loader = KiwiClassProbe.class.getClassLoader();
        try (BufferedReader reader = new BufferedReader(new FileReader(args[0]))) {
            for (String name; (name = reader.readLine()) != null; ) {
                count++;
                try {
                    Class.forName(name, false, loader);
                } catch (LinkageError | ClassNotFoundException e) {
                    System.err.println("ERROR " + name + " " + e);
                    failed++;
                }
            }
        }
        System.out.println("Checked " + count + ", failed " + failed);
        if (failed > 0 || count == 0) System.exit(1);
    }
}
