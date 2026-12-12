package android.content;
import android.os.UserHandle;
public abstract class Context {
    public static final int BIND_AUTO_CREATE = 1;
    public static final int BIND_IMPORTANT = 64;
    public abstract Context getApplicationContext();
    public abstract boolean bindServiceAsUser(Intent service, ServiceConnection conn, int flags, UserHandle user);
}
