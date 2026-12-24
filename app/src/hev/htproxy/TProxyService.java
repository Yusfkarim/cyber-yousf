package hev.htproxy;

/** JNI binding for hev-socks5-tunnel (MIT, heiher/hev-socks5-tunnel).
 *  The native library registers its natives to this exact class. */
public final class TProxyService {
    private TProxyService() { }
    static {
        System.loadLibrary("hev-socks5-tunnel");
    }
    public static native boolean TProxyStartService(String config_path, int fd);
    public static native boolean TProxyStopService();
    public static native boolean TProxyIsRunning();
    public static native long[] TProxyGetStats();
}
