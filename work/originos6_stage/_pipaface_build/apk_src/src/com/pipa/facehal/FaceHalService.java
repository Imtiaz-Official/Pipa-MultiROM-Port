package com.pipa.facehal;

import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.os.Binder;
import android.os.IBinder;
import android.os.Parcel;
import android.os.ParcelFileDescriptor;
import android.os.Process;
import android.os.RemoteException;
import android.os.SystemClock;
import android.util.Log;

import com.megvii.facepp.sdk.Lite;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileDescriptor;
import java.io.FileOutputStream;
import java.io.FileReader;
import java.io.FileWriter;
import java.io.IOException;
import java.io.InputStream;
import java.io.PrintWriter;
import java.lang.reflect.Method;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

public final class FaceHalService extends Service {
    private static final String TAG = "PipaFaceHalService";
    private static final String DESCRIPTOR = "com.pipa.facehal.IPipaFaceService";

    private static final int TX_PING = 1;
    private static final int TX_ENROLL_STEP = 2;
    private static final int TX_AUTHENTICATE_FRAME = 3;
    private static final int TX_ENUMERATE = 4;
    private static final int TX_REMOVE = 5;
    private static final int TX_CANCEL_ENROLL = 6;
    private static final int TX_STOP_AUTH = 7;

    private static final int RAW_W = 640;
    private static final int RAW_H = 480;
    private static final int FRAME_BYTES = RAW_W * RAW_H * 3 / 2;
    private static final int ENROLL_STEPS = 5;
    private static final int DEFAULT_MIN_MATCH_SCORE = 68;

    // Helper status codes matching PipaFaceHal.java
    private static final int H_NOT_ENROLLED = -2;
    private static final int H_ERROR = -1;
    private static final int H_OK = 0;
    private static final int H_NO_FACE = 1;
    private static final int H_TOO_SMALL = 2;
    private static final int H_TOO_LARGE = 3;
    private static final int H_INSUFFICIENT = 4;
    private static final int H_MULTI_FACE = 5;
    private static final int H_DIFF_FACE = 6;
    private static final int H_MISMATCH = 10;
    private static final int H_KEEP_MORE = 20;
    private static final int H_ENROLL_DONE = 99;

    // Megvii Lite return codes
    private static final int MG_OK = 0;
    private static final int MG_NO_FACE = 5;
    private static final int MG_TOO_SMALL = 6;
    private static final int MG_TOO_LARGE = 7;
    private static final int MG_LIVE_ATTACK = 14;
    private static final int MG_KEEP = 19;
    private static final int MG_MULTI_FACE = 27;

    private static final int MODE_IDLE = 0;
    private static final int MODE_ENROLL = 1;
    private static final int MODE_AUTH = 2;

    private final Object mLock = new Object();
    private boolean mEngineInit = false;
    private int mActiveUserId = -1;
    private int mMode = MODE_IDLE;
    private int mLastGoodAngle = 0;
    private String mModelVersion = "uninit";

    private final byte[] mFrameBuf = new byte[FRAME_BYTES];
    private final byte[] mFeatBuf = new byte[Lite.FEATURE_SIZE];
    private final byte[] mImgBuf = new byte[Lite.IMAGE_SIZE];
    private final int[] mScores = new int[Lite.RESULT_SIZE];
    private final ArrayDeque<String> mRingLog = new ArrayDeque<>(50);

    private final Binder mBinder = new Binder() {
        @Override
        protected boolean onTransact(int code, Parcel data, Parcel reply, int flags) throws RemoteException {
            int uid = Binder.getCallingUid();
            if (uid != Process.SYSTEM_UID && uid != Process.ROOT_UID) {
                throw new SecurityException("Unauthorized uid=" + uid);
            }
            if (code == INTERFACE_TRANSACTION) {
                reply.writeString(DESCRIPTOR);
                return true;
            }
            switch (code) {
                case TX_PING: {
                    data.enforceInterface(DESCRIPTOR);
                    boolean ok = ensureEngineReady(0);
                    reply.writeNoException();
                    reply.writeInt(ok ? 1 : 0);
                    return true;
                }
                case TX_ENROLL_STEP: {
                    data.enforceInterface(DESCRIPTOR);
                    int userId = data.readInt();
                    ParcelFileDescriptor pfd = data.readInt() != 0
                            ? ParcelFileDescriptor.CREATOR.createFromParcel(data) : null;
                    int memSize = data.readInt();
                    int faceId = data.readInt();
                    int stepIdx = data.readInt();
                    int rc = handleEnrollStep(userId, pfd, memSize, faceId, stepIdx);
                    reply.writeNoException();
                    reply.writeInt(rc);
                    return true;
                }
                case TX_AUTHENTICATE_FRAME: {
                    data.enforceInterface(DESCRIPTOR);
                    int userId = data.readInt();
                    ParcelFileDescriptor pfd = data.readInt() != 0
                            ? ParcelFileDescriptor.CREATOR.createFromParcel(data) : null;
                    int memSize = data.readInt();
                    int[] outBest = new int[2];
                    int rc = handleAuthenticateFrame(userId, pfd, memSize, outBest);
                    reply.writeNoException();
                    reply.writeInt(rc);
                    reply.writeInt(outBest[0]);
                    reply.writeInt(outBest[1]);
                    return true;
                }
                case TX_ENUMERATE: {
                    data.enforceInterface(DESCRIPTOR);
                    int userId = data.readInt();
                    int[] ids = handleEnumerate(userId);
                    reply.writeNoException();
                    reply.writeIntArray(ids);
                    return true;
                }
                case TX_REMOVE: {
                    data.enforceInterface(DESCRIPTOR);
                    int userId = data.readInt();
                    int[] targetIds = data.createIntArray();
                    int[] removed = handleRemove(userId, targetIds);
                    reply.writeNoException();
                    reply.writeIntArray(removed);
                    return true;
                }
                case TX_CANCEL_ENROLL: {
                    data.enforceInterface(DESCRIPTOR);
                    int userId = data.readInt();
                    handleResetMode(userId, "CANCEL_ENROLL");
                    reply.writeNoException();
                    return true;
                }
                case TX_STOP_AUTH: {
                    data.enforceInterface(DESCRIPTOR);
                    int userId = data.readInt();
                    handleResetMode(userId, "STOP_AUTH");
                    reply.writeNoException();
                    return true;
                }
                default:
                    return super.onTransact(code, data, reply, flags);
            }
        }
    };

    private Context deCtx() {
        return createDeviceProtectedStorageContext();
    }

    private void rlog(String msg) {
        String line = SystemClock.elapsedRealtime() + "ms: " + msg;
        synchronized (mRingLog) {
            if (mRingLog.size() >= 50) mRingLog.removeFirst();
            mRingLog.addLast(line);
        }
    }

    private static int getMinMatchScore() {
        try {
            Class<?> sp = Class.forName("android.os.SystemProperties");
            Method m = sp.getMethod("getInt", String.class, int.class);
            int val = (Integer) m.invoke(null, "persist.sys.pipa.face_score", DEFAULT_MIN_MATCH_SCORE);
            if (val >= 50 && val <= 99) return val;
        } catch (Throwable ignored) {}
        return DEFAULT_MIN_MATCH_SCORE;
    }

    private File dbDirForUser(int userId) {
        File d = new File(deCtx().getFilesDir(), "megvii_db_u" + userId);
        if (!d.exists()) d.mkdirs();
        return d;
    }

    private File idsFileForUser(int userId) {
        return new File(dbDirForUser(userId), "enrolled_ids.txt");
    }

    private List<Integer> readIdsLocked(int userId) {
        List<Integer> out = new ArrayList<>();
        File f = idsFileForUser(userId);
        if (!f.isFile()) return out;
        try (BufferedReader br = new BufferedReader(new FileReader(f))) {
            String s;
            while ((s = br.readLine()) != null) {
                s = s.trim();
                if (!s.isEmpty()) {
                    try {
                        int id = Integer.parseInt(s);
                        if (id > 0 && !out.contains(id)) out.add(id);
                    } catch (NumberFormatException ignored) {}
                }
            }
        } catch (IOException ignored) {}
        return out;
    }

    private void writeIdsLocked(int userId, List<Integer> ids) {
        File f = idsFileForUser(userId);
        try (FileWriter fw = new FileWriter(f, false)) {
            for (int id : ids) {
                fw.write(id + "\n");
            }
        } catch (IOException e) {
            Log.e(TAG, "writeIdsLocked failed", e);
        }
    }

    private File extractAssetIfNeeded(String assetName, File dst) throws IOException {
        if (dst.isFile() && dst.length() > 1024 * 1024) {
            return dst;
        }
        File tmp = new File(dst.getParentFile(), dst.getName() + ".tmp");
        try (InputStream in = getAssets().open(assetName);
             FileOutputStream out = new FileOutputStream(tmp)) {
            byte[] buf = new byte[65536];
            int n;
            while ((n = in.read(buf)) >= 0) {
                out.write(buf, 0, n);
            }
            out.flush();
        }
        if (dst.exists()) dst.delete();
        if (!tmp.renameTo(dst)) {
            throw new IOException("renameTo failed for " + dst);
        }
        return dst;
    }

    private boolean ensureEngineReady(int userId) {
        synchronized (mLock) {
            if (mEngineInit && mActiveUserId == userId) {
                return true;
            }
            Lite lite = Lite.getInstance();
            if (mEngineInit) {
                try {
                    if (mMode != MODE_IDLE) lite.reset();
                    lite.release();
                } catch (Throwable ignored) {}
                mEngineInit = false;
                mMode = MODE_IDLE;
            }
            try {
                File modelDir = new File(deCtx().getFilesDir(), "megvii_models");
                if (!modelDir.exists()) modelDir.mkdirs();
                File modelFile = extractAssetIfNeeded("model_file", new File(modelDir, "model_file"));
                File panoFile = new File(modelDir, "panorama_mgb");
                if (!panoFile.exists()) {
                    try (FileOutputStream fos = new FileOutputStream(panoFile)) {
                        fos.flush();
                    }
                }
                File dbDir = dbDirForUser(userId);
                lite.initHandle(dbDir.getAbsolutePath(), new MegviiEncryptor(dbDir));
                int rc = lite.initAllWithPath(panoFile.getAbsolutePath(), "", modelFile.getAbsolutePath());
                if (rc != 0) {
                    rlog("initAllWithPath failed rc=" + rc);
                    return false;
                }
                mModelVersion = lite.getVersion();
                // Restore persisted face templates if feature files exist
                File featFile = new File(dbDir, "feature");
                if (featFile.isFile() && featFile.length() > 0) {
                    lite.prepare();
                    int rest = lite.restoreFeature();
                    lite.reset();
                    rlog("init u=" + userId + " ver=" + mModelVersion + " restore=" + rest);
                } else {
                    // Drop any stale ID index if native feature file was removed
                    writeIdsLocked(userId, new ArrayList<>());
                    rlog("init u=" + userId + " ver=" + mModelVersion + " clean");
                }
                mEngineInit = true;
                mActiveUserId = userId;
                mMode = MODE_IDLE;
                return true;
            } catch (Throwable t) {
                rlog("ensureEngineReady err: " + t.getMessage());
                Log.e(TAG, "ensureEngineReady failed", t);
                return false;
            }
        }
    }

    private void switchModeLocked(int targetMode) {
        Lite lite = Lite.getInstance();
        if (mMode != targetMode) {
            if (mMode != MODE_IDLE) {
                lite.reset();
            }
            if (targetMode != MODE_IDLE) {
                lite.prepare();
                lite.setDetectArea(0, 0, 640, 640);
            }
            mMode = targetMode;
        }
    }

    private int[] angleOrder() {
        int[] base = { mLastGoodAngle, 0, 270, 90, 180 };
        int[] res = new int[4];
        int n = 0;
        for (int a : base) {
            boolean seen = false;
            for (int i = 0; i < n; i++) {
                if (res[i] == a) { seen = true; break; }
            }
            if (!seen) res[n++] = a;
        }
        return Arrays.copyOf(res, n);
    }

    private static int mapHelpCode(int mgRc) {
        switch (mgRc) {
            case MG_NO_FACE:
                return H_NO_FACE;
            case MG_TOO_SMALL:
                return H_TOO_SMALL;
            case MG_TOO_LARGE:
                return H_TOO_LARGE;
            case MG_MULTI_FACE:
                return H_MULTI_FACE;
            default:
                return H_INSUFFICIENT;
        }
    }

    private int handleEnrollStep(int userId, ParcelFileDescriptor pfd, int memSize, int faceId, int stepIdx) {
        try {
            if (pfd == null) return H_ERROR;
            if (!ensureEngineReady(userId)) return H_ERROR;
            if (stepIdx < 0 || stepIdx >= ENROLL_STEPS) return H_ERROR;

            synchronized (mLock) {
                int shmRc = FaceEngine.nativeReadSharedFd(pfd.getFd(), memSize, mFrameBuf, FRAME_BYTES);
                if (shmRc != 0) {
                    rlog("enroll shm err=" + shmRc);
                    return H_ERROR;
                }
                Lite lite = Lite.getInstance();
                switchModeLocked(MODE_ENROLL);

                // Single-template Megvii DB: clear any pre-existing template if starting fresh
                if (stepIdx == 0 && !readIdsLocked(userId).isEmpty()) {
                    purgeAllLocked(userId);
                    switchModeLocked(MODE_ENROLL);
                }

                int[] outId = new int[1];
                int chosenAngle = mLastGoodAngle;
                int mgRc = MG_NO_FACE;
                for (int ang : angleOrder()) {
                    chosenAngle = ang;
                    mgRc = lite.saveFeature(mFrameBuf, RAW_W, RAW_H, ang, true, mFeatBuf, mImgBuf, outId);
                    if (mgRc != MG_NO_FACE) {
                        mLastGoodAngle = ang;
                        break;
                    }
                }
                rlog("ENROLL step=" + stepIdx + " ang=" + chosenAngle + " mgRc=" + mgRc + " slot=" + outId[0]);

                if (mgRc == MG_OK) {
                    lite.reset();
                    mMode = MODE_IDLE;
                    List<Integer> ids = new ArrayList<>();
                    ids.add(faceId > 0 ? faceId : 1);
                    writeIdsLocked(userId, ids);
                    return H_ENROLL_DONE;
                }
                if (mgRc == MG_KEEP) {
                    return (stepIdx < ENROLL_STEPS - 1) ? H_OK : H_KEEP_MORE;
                }
                return mapHelpCode(mgRc);
            }
        } finally {
            if (pfd != null) {
                try { pfd.close(); } catch (IOException ignored) {}
            }
        }
    }

    private int handleAuthenticateFrame(int userId, ParcelFileDescriptor pfd, int memSize, int[] outBest) {
        try {
            if (pfd == null) return H_ERROR;
            if (!ensureEngineReady(userId)) return H_ERROR;

            synchronized (mLock) {
                List<Integer> ids = readIdsLocked(userId);
                File featFile = new File(dbDirForUser(userId), "feature");
                if (ids.isEmpty() || !featFile.isFile() || featFile.length() == 0) {
                    return H_NOT_ENROLLED;
                }
                int shmRc = FaceEngine.nativeReadSharedFd(pfd.getFd(), memSize, mFrameBuf, FRAME_BYTES);
                if (shmRc != 0) {
                    rlog("auth shm err=" + shmRc);
                    return H_ERROR;
                }

                Lite lite = Lite.getInstance();
                switchModeLocked(MODE_AUTH);

                int chosenAngle = mLastGoodAngle;
                int mgRc = MG_NO_FACE;
                Arrays.fill(mScores, -1);
                for (int ang : angleOrder()) {
                    chosenAngle = ang;
                    mgRc = lite.compare(mFrameBuf, RAW_W, RAW_H, ang, true, true, mScores);
                    if (mgRc != MG_NO_FACE) {
                        mLastGoodAngle = ang;
                        break;
                    }
                }

                int compScore = mScores[2];
                int liveScore = mScores[3];
                int minScore = getMinMatchScore();
                int faceId = ids.get(0);
                outBest[0] = faceId;
                outBest[1] = compScore;

                rlog("AUTH ang=" + chosenAngle + " mgRc=" + mgRc + " score=" + compScore
                        + " (min=" + minScore + ") live=" + liveScore);

                if (mgRc == MG_OK && compScore >= minScore) {
                    return H_OK;
                }
                if (mgRc == MG_NO_FACE) {
                    return H_NO_FACE;
                }
                if (mgRc == MG_LIVE_ATTACK) {
                    // Signal caller via outBest[1] < 0 or standard mismatch
                    outBest[1] = -MG_LIVE_ATTACK;
                }
                return H_MISMATCH;
            }
        } finally {
            if (pfd != null) {
                try { pfd.close(); } catch (IOException ignored) {}
            }
        }
    }

    private int[] handleEnumerate(int userId) {
        ensureEngineReady(userId);
        synchronized (mLock) {
            File featFile = new File(dbDirForUser(userId), "feature");
            if (!featFile.isFile() || featFile.length() == 0) {
                return new int[0];
            }
            List<Integer> ids = readIdsLocked(userId);
            int[] arr = new int[ids.size()];
            for (int i = 0; i < ids.size(); i++) arr[i] = ids.get(i);
            return arr;
        }
    }

    private void purgeAllLocked(int userId) {
        Lite lite = Lite.getInstance();
        if (mMode != MODE_IDLE) {
            try { lite.reset(); } catch (Throwable ignored) {}
            mMode = MODE_IDLE;
        }
        for (int slot = 0; slot < 5; slot++) {
            try { lite.deleteFeature(slot); } catch (Throwable ignored) {}
        }
        File dbDir = dbDirForUser(userId);
        File[] files = dbDir.listFiles();
        if (files != null) {
            for (File f : files) {
                String n = f.getName();
                if (n.startsWith("feature") || n.startsWith("restore_") || n.equals("enrolled_ids.txt")) {
                    f.delete();
                }
            }
        }
        try { lite.release(); } catch (Throwable ignored) {}
        mEngineInit = false;
        rlog("purged Megvii DB u=" + userId);
    }

    private int[] handleRemove(int userId, int[] targetIds) {
        ensureEngineReady(userId);
        synchronized (mLock) {
            List<Integer> cur = readIdsLocked(userId);
            List<Integer> removed = new ArrayList<>();
            if (targetIds != null) {
                for (int id : targetIds) {
                    if (cur.contains(id)) removed.add(id);
                }
            }
            if (!removed.isEmpty() || !cur.isEmpty()) {
                purgeAllLocked(userId);
                ensureEngineReady(userId);
            }
            int[] out = new int[removed.size()];
            for (int i = 0; i < removed.size(); i++) out[i] = removed.get(i);
            return out;
        }
    }

    private void handleResetMode(int userId, String why) {
        synchronized (mLock) {
            if (mEngineInit && mMode != MODE_IDLE) {
                try { Lite.getInstance().reset(); } catch (Throwable ignored) {}
                mMode = MODE_IDLE;
                rlog("reset (" + why + ") u=" + userId);
            }
        }
    }

    @Override
    protected void dump(FileDescriptor fd, PrintWriter pw, String[] args) {
        synchronized (mLock) {
            pw.println("PipaFaceHalService (Megvii Face++)");
            pw.println("  engineInit=" + mEngineInit + " activeUser=" + mActiveUserId
                    + " mode=" + mMode + " ver=" + mModelVersion);
            pw.println("  lastGoodAngle=" + mLastGoodAngle + " minMatchScore=" + getMinMatchScore());
            if (mActiveUserId >= 0) {
                File featFile = new File(dbDirForUser(mActiveUserId), "feature");
                pw.println("  ids=" + readIdsLocked(mActiveUserId)
                        + " featureBytes=" + (featFile.isFile() ? featFile.length() : 0));
            }
        }
        synchronized (mRingLog) {
            pw.println("  recentEvents (" + mRingLog.size() + "):");
            for (String s : mRingLog) {
                pw.println("    " + s);
            }
        }
    }

    @Override
    public void onCreate() {
        super.onCreate();
        rlog("onCreate");
    }

    @Override
    public IBinder onBind(Intent intent) {
        return mBinder;
    }

    @Override
    public void onDestroy() {
        synchronized (mLock) {
            if (mEngineInit) {
                try {
                    if (mMode != MODE_IDLE) Lite.getInstance().reset();
                    Lite.getInstance().release();
                } catch (Throwable ignored) {}
                mEngineInit = false;
                mMode = MODE_IDLE;
            }
        }
        super.onDestroy();
    }
}
