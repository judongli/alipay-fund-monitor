import java.io.File;
import java.io.FileOutputStream;
import pxb.android.tinysign.TinySign;

/** Uses the upstream AutoX v6 default signer. Verify against the installed
 * certificate before attempting a data-preserving local update. */
public class SignAutoXCompat {
    public static void main(String[] args) throws Exception {
        if (args.length != 2) {
            throw new IllegalArgumentException("Usage: SignAutoXCompat unpacked-apk output.apk");
        }
        try (FileOutputStream output = new FileOutputStream(args[1])) {
            TinySign.sign(new File(args[0]), output);
        }
    }
}
