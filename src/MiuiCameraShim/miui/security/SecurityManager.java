package miui.security;

public class SecurityManager {
    public boolean getApplicationAccessControlEnabled(String pkg) {
        return false;
    }

    public boolean checkAccessControlPass(String pkg) {
        return true;
    }
}
