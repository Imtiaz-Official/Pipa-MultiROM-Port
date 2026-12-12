package com.pipa.face;

import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.ServiceConnection;
import android.hardware.biometrics.common.CommonProps;
import android.hardware.biometrics.common.ComponentInfo;
import android.hardware.biometrics.common.ICancellationSignal;
import android.hardware.biometrics.common.OperationContext;
import android.hardware.biometrics.face.BaseFrame;
import android.hardware.biometrics.face.EnrollmentFrame;
import android.hardware.biometrics.face.EnrollmentStageConfig;
import android.hardware.biometrics.face.FaceEnrollOptions;
import android.hardware.biometrics.face.IFace;
import android.hardware.biometrics.face.ISession;
import android.hardware.biometrics.face.ISessionCallback;
import android.hardware.biometrics.face.SensorProps;
import android.hardware.common.NativeHandle;
import android.hardware.keymaster.HardwareAuthToken;
import android.os.Binder;
import android.os.Environment;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.IBinder;
import android.os.Parcel;
import android.os.ParcelFileDescriptor;
import android.os.RemoteException;
import android.os.SystemClock;
import android.os.UserHandle;
import android.util.Slog;

import com.android.server.biometrics.HardwareAuthTokenUtils;
import com.android.server.biometrics.sensors.face.IVivoFaceService;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileDescriptor;
import java.io.FileReader;
import java.io.FileWriter;
import java.io.IOException;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Random;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

import vendor.vivo.hardware.biometrics.face.ISessionCallbackExt;
import vendor.vivo.hardware.biometrics.face.ISessionExt;

/**
 * Software 2D RGB Camera Face HAL bridge running inside system_server.
 * Exposes AIDL IFace/ISession + Vivo ISessionExt and delegates ML inference
 * to com.pipa.facehal.FaceHalService (/product/priv-app/PipaFaceService).
 */
public final class PipaFaceHal extends IFace.Stub {
    private static final String TAG = "PipaFaceHal";

    private static final String HELPER_PKG = "com.pipa.facehal";
    private static final String HELPER_CLS = "com.pipa.facehal.FaceHalService";
    private static final String HELPER_DESC = "com.pipa.facehal.IPipaFaceService";

    private static final int TX_PING = 1;
    private static final int TX_ENROLL_STEP = 2;
    private static final int TX_AUTHENTICATE_FRAME = 3;
    private static final int TX_ENUMERATE = 4;
    private static final int TX_REMOVE = 5;
    private static final int TX_CANCEL_ENROLL = 6;
    private static final int TX_STOP_AUTH = 7;

    // Vivo HAL commands (from CommandConstants.java)
    private static final int CMD_HIDL_WRITE_FACE_DATA = 1002;
    private static final int CMD_HIDL_USER_REMOVED = 1015;
    private static final int CMD_HIDL_SET_ACTIVE_USER = 1017;

    // Vivo FaceUIManagerServiceAdapter / FaceUI algorithm result channels
    private static final int ALG_RES_CHANNEL_MAIN = 3259;   // 0xcbb: 0=ok, -34=fail
    private static final int ALG_RES_NEXT_FRAME = 3260;     // 0xcbc: FaceUI sets mWriteFaceData=true
    private static final int ALG_RES_AUTH_USER_ID = 3261;   // 0xcbd: sets FaceAuthenticationClient.mHalAuthUserId

    private static final int SHARED_MEM_SIZE = 0x713b8; // 463800 bytes

    private static final int STATE_IDLE = 0;
    private static final int STATE_ENROLLING = 1;
    private static final int STATE_AUTHENTICATING = 2;

    private static final int ENROLL_STEPS = 5;
    private static final long ENROLL_STEP_MIN_INTERVAL_MS = 180L;
    private static final long AUTH_TIMEOUT_MS = 4200L;
    private static final int AUTH_MAX_MISMATCH_FRAMES = 8;

    // Helper status codes matching FaceHalService.java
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

    private static volatile PipaFaceHal sInstance;

    private final Context mContext;
    private final HandlerThread mWorkerThread;
    private final Handler mWorkerHandler;
    private final Random mRng = new Random();

    private volatile IVivoFaceService mVivoFaceService;
    private volatile SessionImpl mCurrentSession;

    private final Object mBindLock = new Object();
    private IBinder mRemote;
    private CountDownLatch mBindLatch;
    private boolean mBound = false;

    private final ISessionExt.Stub mSessionExt = new ISessionExt.Stub() {
        @Override
        public void sendCommand(int cmd, int extra, int param, String bundle) {
            handleSendCommand(cmd, extra, param, bundle);
        }

        @Override
        public void obtainISession(ISession session, ISessionCallbackExt cbExt) {
            if (session instanceof SessionImpl) {
                ((SessionImpl) session).setCallbackExt(cbExt);
            } else if (mCurrentSession != null) {
                mCurrentSession.setCallbackExt(cbExt);
            }
            Slog.i(TAG, "obtainISession linked cbExt=" + (cbExt != null));
        }

        @Override
        public void sendhandle(NativeHandle handle) {
            // No hardware preview surface needed; apps draw Camera2 directly.
        }

        @Override
        public int getInterfaceVersion() {
            return 1;
        }

        @Override
        public String getInterfaceHash() {
            return "d9f150ddbbea347eceeaa2fa37c727baeb89b1b4";
        }
    };

    private PipaFaceHal(Context context) {
        mContext = context.getApplicationContext() != null ? context.getApplicationContext() : context;
        mWorkerThread = new HandlerThread("PipaFaceHalWorker");
        mWorkerThread.start();
        mWorkerHandler = new Handler(mWorkerThread.getLooper());
        Slog.i(TAG, "Created PipaFaceHal instance");
    }

    public static PipaFaceHal getInstance(Context context) {
        if (sInstance == null) {
            synchronized (PipaFaceHal.class) {
                if (sInstance == null) {
                    sInstance = new PipaFaceHal(context);
                }
            }
        }
        return sInstance;
    }

    public static SensorProps[] getSensorPropsArray() {
        ComponentInfo comp = new ComponentInfo();
        comp.componentId = "pipa_2d_rgb_face";
        comp.hardwareVersion = "1.0";
        comp.firmwareVersion = "1.0";
        comp.serialNumber = "pipa";
        comp.softwareVersion = "1.0";

        CommonProps common = new CommonProps();
        common.sensorId = 0;
        common.sensorStrength = 0; // CONVENIENCE (Weak)
        common.maxEnrollmentsPerUser = 5;
        common.componentInfo = new ComponentInfo[]{comp};

        SensorProps sp = new SensorProps();
        sp.commonProps = common;
        sp.sensorType = 1; // RGB
        sp.supportsDetectInteraction = false;
        sp.halControlsPreview = false;
        sp.previewDisplayId = 0;
        sp.enrollPreviewWidth = 640;
        sp.enrollPreviewHeight = 480;
        return new SensorProps[]{sp};
    }

    public IBinder getSessionExtBinder() {
        return mSessionExt;
    }

    public void setVivoFaceService(IVivoFaceService vivoFaceService) {
        mVivoFaceService = vivoFaceService;
    }

    @Override
    public SensorProps[] getSensorProps() {
        return getSensorPropsArray();
    }

    @Override
    public ISession createSession(int sensorId, int userId, ISessionCallback cb) {
        SessionImpl s = new SessionImpl(userId, cb);
        mCurrentSession = s;
        // Proactively warm-bind helper service when session opens
        mWorkerHandler.post(this::ensureHelperBound);
        return s;
    }

    @Override
    public int getInterfaceVersion() {
        return 4;
    }

    @Override
    public String getInterfaceHash() {
        return "c43fbb9be4a662cc9ace640dba21cccdb84c6c21";
    }

    private IBinder ensureHelperBound() {
        IBinder remote;
        CountDownLatch latch;
        synchronized (mBindLock) {
            if (mRemote != null && mRemote.pingBinder()) {
                return mRemote;
            }
            mRemote = null;
            if (!mBound) {
                Intent intent = new Intent();
                intent.setComponent(new ComponentName(HELPER_PKG, HELPER_CLS));
                mBindLatch = new CountDownLatch(1);
                final long token = Binder.clearCallingIdentity();
                try {
                    mBound = mContext.bindServiceAsUser(intent, mServiceConn,
                            Context.BIND_AUTO_CREATE | Context.BIND_IMPORTANT, UserHandle.SYSTEM);
                    Slog.i(TAG, "bindServiceAsUser(com.pipa.facehal) -> " + mBound);
                } catch (Throwable t) {
                    Slog.e(TAG, "bindServiceAsUser failed", t);
                    mBound = false;
                } finally {
                    Binder.restoreCallingIdentity(token);
                }
            }
            latch = mBindLatch;
        }
        if (latch != null) {
            try {
                latch.await(3500, TimeUnit.MILLISECONDS);
            } catch (InterruptedException ignored) {}
        }
        synchronized (mBindLock) {
            remote = mRemote;
        }
        return remote;
    }

    private final ServiceConnection mServiceConn = new ServiceConnection() {
        @Override
        public void onServiceConnected(ComponentName name, IBinder service) {
            synchronized (mBindLock) {
                mRemote = service;
                if (mBindLatch != null) {
                    mBindLatch.countDown();
                }
            }
            Slog.i(TAG, "Connected to " + name);
            mWorkerHandler.post(() -> {
                IBinder r = ensureHelperBound();
                if (r != null) {
                    callPing(r);
                }
            });
        }

        @Override
        public void onServiceDisconnected(ComponentName name) {
            synchronized (mBindLock) {
                mRemote = null;
                mBound = false;
            }
            Slog.w(TAG, "Disconnected from " + name);
        }
    };

    private boolean callPing(IBinder remote) {
        Parcel data = Parcel.obtain();
        Parcel reply = Parcel.obtain();
        try {
            data.writeInterfaceToken(HELPER_DESC);
            remote.transact(TX_PING, data, reply, 0);
            reply.readException();
            return reply.readInt() != 0;
        } catch (Throwable t) {
            Slog.e(TAG, "callPing failed", t);
            return false;
        } finally {
            reply.recycle();
            data.recycle();
        }
    }

    private ParcelFileDescriptor dupSharedFd() {
        IVivoFaceService vivo = mVivoFaceService;
        if (vivo == null) return null;
        try {
            FileDescriptor raw = vivo.getShareMemoryFd(SHARED_MEM_SIZE, "android");
            if (raw == null || !raw.valid()) {
                return null;
            }
            return ParcelFileDescriptor.dup(raw);
        } catch (Throwable t) {
            Slog.e(TAG, "dupSharedFd failed", t);
            return null;
        }
    }

    private int callEnrollStep(IBinder remote, int userId, ParcelFileDescriptor pfd, int faceId, int stepIdx) {
        Parcel data = Parcel.obtain();
        Parcel reply = Parcel.obtain();
        try {
            data.writeInterfaceToken(HELPER_DESC);
            data.writeInt(userId);
            data.writeInt(1);
            pfd.writeToParcel(data, 0);
            data.writeInt(SHARED_MEM_SIZE);
            data.writeInt(faceId);
            data.writeInt(stepIdx);
            remote.transact(TX_ENROLL_STEP, data, reply, 0);
            reply.readException();
            return reply.readInt();
        } catch (Throwable t) {
            Slog.e(TAG, "callEnrollStep failed", t);
            return H_ERROR;
        } finally {
            reply.recycle();
            data.recycle();
            try { pfd.close(); } catch (IOException ignored) {}
        }
    }

    private int callAuthFrame(IBinder remote, int userId, ParcelFileDescriptor pfd, int[] outBest) {
        Parcel data = Parcel.obtain();
        Parcel reply = Parcel.obtain();
        try {
            data.writeInterfaceToken(HELPER_DESC);
            data.writeInt(userId);
            data.writeInt(1);
            pfd.writeToParcel(data, 0);
            data.writeInt(SHARED_MEM_SIZE);
            remote.transact(TX_AUTHENTICATE_FRAME, data, reply, 0);
            reply.readException();
            int rc = reply.readInt();
            outBest[0] = reply.readInt();
            outBest[1] = reply.readInt();
            return rc;
        } catch (Throwable t) {
            Slog.e(TAG, "callAuthFrame failed", t);
            return H_ERROR;
        } finally {
            reply.recycle();
            data.recycle();
            try { pfd.close(); } catch (IOException ignored) {}
        }
    }

    private int[] callRemove(IBinder remote, int userId, int[] ids) {
        Parcel data = Parcel.obtain();
        Parcel reply = Parcel.obtain();
        try {
            data.writeInterfaceToken(HELPER_DESC);
            data.writeInt(userId);
            data.writeIntArray(ids);
            remote.transact(TX_REMOVE, data, reply, 0);
            reply.readException();
            return reply.createIntArray();
        } catch (Throwable t) {
            Slog.e(TAG, "callRemove failed", t);
            return new int[0];
        } finally {
            reply.recycle();
            data.recycle();
        }
    }

    private void callCancelEnroll(IBinder remote, int userId) {
        Parcel data = Parcel.obtain();
        Parcel reply = Parcel.obtain();
        try {
            data.writeInterfaceToken(HELPER_DESC);
            data.writeInt(userId);
            remote.transact(TX_CANCEL_ENROLL, data, reply, 0);
            reply.readException();
        } catch (Throwable t) {
            Slog.w(TAG, "callCancelEnroll failed", t);
        } finally {
            reply.recycle();
            data.recycle();
        }
    }

    private void callStopAuth(IBinder remote, int userId) {
        Parcel data = Parcel.obtain();
        Parcel reply = Parcel.obtain();
        try {
            data.writeInterfaceToken(HELPER_DESC);
            data.writeInt(userId);
            remote.transact(TX_STOP_AUTH, data, reply, 0);
            reply.readException();
        } catch (Throwable t) {
            Slog.w(TAG, "callStopAuth failed", t);
        } finally {
            reply.recycle();
            data.recycle();
        }
    }

    // Fast boot-safe persistent face ID index owned by system_server
    private static File idIndexFile(int userId) {
        File dir = Environment.getDataSystemDeDirectory(userId);
        return new File(dir, "pipaface_ids.txt");
    }

    private static synchronized List<Integer> readIdsFromSystemIndex(int userId) {
        List<Integer> ids = new ArrayList<>();
        File f = idIndexFile(userId);
        if (!f.isFile()) return ids;
        try (BufferedReader br = new BufferedReader(new FileReader(f))) {
            String line;
            while ((line = br.readLine()) != null) {
                line = line.trim();
                if (!line.isEmpty()) {
                    try {
                        int id = Integer.parseInt(line);
                        if (id > 0 && !ids.contains(id)) ids.add(id);
                    } catch (NumberFormatException ignored) {}
                }
            }
        } catch (IOException e) {
            Slog.e(TAG, "Failed reading " + f, e);
        }
        return ids;
    }

    private static synchronized void writeIdsToSystemIndex(int userId, List<Integer> ids) {
        File f = idIndexFile(userId);
        File parent = f.getParentFile();
        if (parent != null && !parent.exists()) parent.mkdirs();
        File tmp = new File(parent, "pipaface_ids.tmp");
        try (FileWriter fw = new FileWriter(tmp)) {
            for (Integer id : ids) {
                fw.write(id.toString());
                fw.write('\n');
            }
            fw.flush();
        } catch (IOException e) {
            Slog.e(TAG, "Failed writing " + f, e);
            tmp.delete();
            return;
        }
        if (!tmp.renameTo(f)) {
            f.delete();
            tmp.renameTo(f);
        }
    }

    private static synchronized void addIdToSystemIndex(int userId, int faceId) {
        List<Integer> ids = readIdsFromSystemIndex(userId);
        if (!ids.contains(faceId)) {
            ids.add(faceId);
            writeIdsToSystemIndex(userId, ids);
        }
    }

    private static synchronized int nextFreeFaceId(int userId) {
        List<Integer> ids = readIdsFromSystemIndex(userId);
        int maxId = 0;
        for (int id : ids) {
            if (id > maxId) maxId = id;
        }
        return maxId + 1;
    }

    private static synchronized void removeIdsFromSystemIndex(int userId, int[] targetIds) {
        if (targetIds == null || targetIds.length == 0) return;
        List<Integer> ids = readIdsFromSystemIndex(userId);
        boolean changed = false;
        for (int t : targetIds) {
            if (ids.remove(Integer.valueOf(t))) {
                changed = true;
            }
        }
        if (changed) {
            writeIdsToSystemIndex(userId, ids);
        }
    }

    private void handleSendCommand(int cmd, int extra, int param, String bundle) {
        if (cmd == CMD_HIDL_WRITE_FACE_DATA) {
            SessionImpl s = mCurrentSession;
            if (s != null) {
                s.onFrameReady();
            }
        } else if (cmd == CMD_HIDL_USER_REMOVED) {
            mWorkerHandler.post(() -> {
                List<Integer> all = readIdsFromSystemIndex(extra);
                if (!all.isEmpty()) {
                    int[] arr = new int[all.size()];
                    for (int i = 0; i < all.size(); i++) arr[i] = all.get(i);
                    removeIdsFromSystemIndex(extra, arr);
                    IBinder r = ensureHelperBound();
                    if (r != null) callRemove(r, extra, arr);
                }
            });
        } else if (cmd == CMD_HIDL_SET_ACTIVE_USER) {
            Slog.d(TAG, "CMD_HIDL_SET_ACTIVE_USER extra=" + extra);
        }
    }

    private final class SessionImpl extends ISession.Stub {
        private final int mUserId;
        private final ISessionCallback mCb;
        private volatile ISessionCallbackExt mCbExt;

        private final Object mOpLock = new Object();
        private int mState = STATE_IDLE;
        private int mOpToken = 0;

        private int mEnrollFaceId = 1;
        private int mEnrollStep = 0;
        private long mLastEnrollStepMs = 0L;
        private boolean mEnrollBackendDone = false;

        private long mAuthStartMs = 0L;
        private int mWrongFaceCount = 0;
        private long mChallenge = 0L;

        SessionImpl(int userId, ISessionCallback cb) {
            mUserId = userId;
            mCb = cb;
        }

        void setCallbackExt(ISessionCallbackExt cbExt) {
            mCbExt = cbExt;
        }

        private ICancellationSignal makeCancelSignal(final int expectedToken) {
            return new ICancellationSignal.Stub() {
                @Override
                public void cancel() {
                    mWorkerHandler.post(() -> handleCancel(expectedToken));
                }

                @Override
                public int getInterfaceVersion() {
                    return 4;
                }

                @Override
                public String getInterfaceHash() {
                    return "8a6cd86630181a4df6f20056259ec200ffe39209";
                }
            };
        }

        private void handleCancel(int token) {
            boolean wasEnrolling = false;
            boolean wasAuthenticating = false;
            boolean wasActive = false;
            synchronized (mOpLock) {
                if (mOpToken == token && mState != STATE_IDLE) {
                    wasEnrolling = (mState == STATE_ENROLLING);
                    wasAuthenticating = (mState == STATE_AUTHENTICATING);
                    mState = STATE_IDLE;
                    wasActive = true;
                }
            }
            if (!wasActive) return;
            if (wasEnrolling) {
                IBinder r = ensureHelperBound();
                if (r != null) callCancelEnroll(r, mUserId);
            } else if (wasAuthenticating) {
                IBinder r = ensureHelperBound();
                if (r != null) callStopAuth(r, mUserId);
            }
            try {
                mCb.onError((byte) 5 /* CANCELED */, 0);
            } catch (RemoteException e) {
                Slog.w(TAG, "onError(CANCELED) failed", e);
            }
        }

        void onFrameReady() {
            final int opState;
            final int token;
            final int faceId;
            final int stepIdx;
            synchronized (mOpLock) {
                opState = mState;
                token = mOpToken;
                faceId = mEnrollFaceId;
                stepIdx = mEnrollStep;
            }
            if (opState == STATE_IDLE) return;

            mWorkerHandler.post(() -> {
                if (opState == STATE_ENROLLING) {
                    processEnrollFrame(token, faceId, stepIdx);
                } else if (opState == STATE_AUTHENTICATING) {
                    processAuthFrame(token);
                }
            });
        }

        private void emitEnrollHelp(int acquiredInfo, int vendorCode) {
            try {
                EnrollmentFrame frame = new EnrollmentFrame();
                frame.stage = 0;
                BaseFrame bf = new BaseFrame();
                bf.acquiredInfo = (byte) acquiredInfo;
                bf.vendorCode = vendorCode;
                bf.isCancellable = true;
                frame.data = bf;
                mCb.onEnrollmentFrame(frame);
            } catch (RemoteException e) {
                Slog.w(TAG, "onEnrollmentFrame failed", e);
            }
        }

        private void processEnrollFrame(int token, int faceId, int stepIdx) {
            final boolean alreadyDone;
            synchronized (mOpLock) {
                if (mState != STATE_ENROLLING || mOpToken != token) return;
                alreadyDone = mEnrollBackendDone;
            }
            int rc;
            if (alreadyDone) {
                rc = H_ENROLL_DONE;
            } else {
                IBinder remote = ensureHelperBound();
                ParcelFileDescriptor pfd = dupSharedFd();
                if (remote == null || pfd == null) {
                    if (pfd != null) try { pfd.close(); } catch (IOException ignored) {}
                    Slog.e(TAG, "processEnrollFrame missing remote/pfd");
                    synchronized (mOpLock) {
                        if (mOpToken == token) mState = STATE_IDLE;
                    }
                    try { mCb.onError((byte) 1 /* UNABLE_TO_PROCESS */, 0); } catch (RemoteException ignored) {}
                    return;
                }
                rc = callEnrollStep(remote, mUserId, pfd, faceId, stepIdx);
                synchronized (mOpLock) {
                    if (mState != STATE_ENROLLING || mOpToken != token) return;
                }
            }

            if (rc == H_ENROLL_DONE || rc == H_OK) {
                long now = SystemClock.elapsedRealtime();
                long diff = now - mLastEnrollStepMs;
                if (mLastEnrollStepMs > 0 && diff < ENROLL_STEP_MIN_INTERVAL_MS) {
                    try { Thread.sleep(ENROLL_STEP_MIN_INTERVAL_MS - diff); } catch (InterruptedException ignored) {}
                }
                int remaining;
                synchronized (mOpLock) {
                    if (mState != STATE_ENROLLING || mOpToken != token) return;
                    if (rc == H_ENROLL_DONE) {
                        mEnrollBackendDone = true;
                    }
                    mLastEnrollStepMs = SystemClock.elapsedRealtime();
                    if (mEnrollBackendDone) {
                        mEnrollStep++;
                    } else if (mEnrollStep < ENROLL_STEPS - 1) {
                        mEnrollStep++;
                    }
                    remaining = ENROLL_STEPS - mEnrollStep;
                    if (!mEnrollBackendDone && remaining <= 0) {
                        remaining = 1;
                    }
                    if (remaining <= 0) {
                        remaining = 0;
                        mState = STATE_IDLE;
                    }
                }
                if (remaining == 0) {
                    addIdToSystemIndex(mUserId, faceId);
                }
                try {
                    mCb.onEnrollmentProgress(faceId, remaining);
                } catch (RemoteException e) {
                    Slog.w(TAG, "onEnrollmentProgress failed", e);
                }
            } else if (rc == H_KEEP_MORE) {
                try { Thread.sleep(60); } catch (InterruptedException ignored) {}
                emitEnrollHelp(0 /* GOOD */, 0);
            } else {
                try { Thread.sleep(80); } catch (InterruptedException ignored) {}
                switch (rc) {
                    case H_NO_FACE:
                        emitEnrollHelp(11 /* NOT_DETECTED */, 0);
                        break;
                    case H_TOO_SMALL:
                        emitEnrollHelp(5 /* TOO_FAR */, 0);
                        break;
                    case H_TOO_LARGE:
                        emitEnrollHelp(4 /* TOO_CLOSE */, 0);
                        break;
                    case H_MULTI_FACE:
                        emitEnrollHelp(22 /* VENDOR */, 2 /* 1002 */);
                        break;
                    case H_DIFF_FACE:
                        emitEnrollHelp(22 /* VENDOR */, 11 /* 1011 */);
                        break;
                    default:
                        emitEnrollHelp(1 /* INSUFFICIENT */, 0);
                        break;
                }
            }
        }

        private void emitAlgResult(int cmd, int res, int extras, String bundle) {
            ISessionCallbackExt ext = mCbExt;
            if (ext != null) {
                try {
                    ext.onFaceAlgorithmResult(cmd, res, extras, bundle);
                } catch (RemoteException e) {
                    Slog.w(TAG, "onFaceAlgorithmResult failed", e);
                }
            }
        }

        private void processAuthFrame(int token) {
            synchronized (mOpLock) {
                if (mState != STATE_AUTHENTICATING || mOpToken != token) return;
            }
            IBinder remote = ensureHelperBound();
            ParcelFileDescriptor pfd = dupSharedFd();
            if (remote == null || pfd == null) {
                if (pfd != null) try { pfd.close(); } catch (IOException ignored) {}
                synchronized (mOpLock) {
                    if (mOpToken == token) mState = STATE_IDLE;
                }
                emitAlgResult(ALG_RES_CHANNEL_MAIN, -34, 0, "");
                try { mCb.onAuthenticationFailed(); } catch (RemoteException ignored) {}
                return;
            }

            int[] best = new int[2];
            int rc = callAuthFrame(remote, mUserId, pfd, best);

            boolean timedOut = false;
            boolean failNow = false;
            synchronized (mOpLock) {
                if (mState != STATE_AUTHENTICATING || mOpToken != token) return;
                long elapsed = SystemClock.elapsedRealtime() - mAuthStartMs;
                if (rc == H_OK && best[0] > 0) {
                    mState = STATE_IDLE;
                } else if (rc == H_NOT_ENROLLED) {
                    mState = STATE_IDLE;
                    failNow = true;
                } else {
                    if (rc == H_MISMATCH) {
                        mWrongFaceCount++;
                        if (mWrongFaceCount >= AUTH_MAX_MISMATCH_FRAMES) {
                            failNow = true;
                        }
                    }
                    if (elapsed >= AUTH_TIMEOUT_MS) {
                        timedOut = true;
                    }
                    if (failNow || timedOut) {
                        mState = STATE_IDLE;
                    }
                }
            }

            if (rc == H_OK && best[0] > 0) {
                callStopAuth(remote, mUserId);
                Slog.i(TAG, "Face unlock MATCH user=" + mUserId + " faceId=" + best[0] + " score=" + best[1]);
                emitAlgResult(ALG_RES_AUTH_USER_ID, mUserId, 0, "");
                emitAlgResult(ALG_RES_CHANNEL_MAIN, 0, 0, "");
                try {
                    HardwareAuthToken hat = HardwareAuthTokenUtils.toHardwareAuthToken(new byte[69]);
                    mCb.onAuthenticationSucceeded(best[0], hat);
                } catch (RemoteException e) {
                    Slog.w(TAG, "onAuthenticationSucceeded failed", e);
                }
            } else if (failNow || timedOut) {
                callStopAuth(remote, mUserId);
                Slog.i(TAG, "Face unlock FAILED user=" + mUserId + " rc=" + rc + " mismatch=" + mWrongFaceCount);
                emitAlgResult(ALG_RES_CHANNEL_MAIN, -34, 0, "");
                try {
                    mCb.onAuthenticationFailed();
                } catch (RemoteException e) {
                    Slog.w(TAG, "onAuthenticationFailed failed", e);
                }
            } else {
                // Ask FaceUI to grab the next front camera frame
                emitAlgResult(ALG_RES_NEXT_FRAME, 0, 0, "");
            }
        }

        private ICancellationSignal startEnrollInternal() {
            int tok;
            synchronized (mOpLock) {
                mOpToken++;
                tok = mOpToken;
                mState = STATE_ENROLLING;
                mEnrollFaceId = nextFreeFaceId(mUserId);
                mEnrollStep = 0;
                mLastEnrollStepMs = 0L;
                mEnrollBackendDone = false;
            }
            mWorkerHandler.post(PipaFaceHal.this::ensureHelperBound);
            Slog.i(TAG, "startEnrollInternal user=" + mUserId + " faceId=" + mEnrollFaceId);
            return makeCancelSignal(tok);
        }

        private ICancellationSignal startAuthenticateInternal() {
            int tok;
            synchronized (mOpLock) {
                mOpToken++;
                tok = mOpToken;
                mState = STATE_AUTHENTICATING;
                mAuthStartMs = SystemClock.elapsedRealtime();
                mWrongFaceCount = 0;
            }
            mWorkerHandler.post(PipaFaceHal.this::ensureHelperBound);
            Slog.i(TAG, "startAuthenticateInternal user=" + mUserId);
            return makeCancelSignal(tok);
        }

        @Override
        public void generateChallenge() {
            mWorkerHandler.post(() -> {
                mChallenge = mRng.nextLong() | 1L;
                try { mCb.onChallengeGenerated(mChallenge); } catch (RemoteException ignored) {}
            });
        }

        @Override
        public void revokeChallenge(long challenge) {
            mWorkerHandler.post(() -> {
                try { mCb.onChallengeRevoked(challenge); } catch (RemoteException ignored) {}
            });
        }

        @Override
        public EnrollmentStageConfig[] getEnrollmentConfig(byte enrollmentType) {
            return new EnrollmentStageConfig[0];
        }

        @Override
        public ICancellationSignal enroll(HardwareAuthToken hat, byte enrollmentType, byte[] features, NativeHandle previewSurface) {
            return startEnrollInternal();
        }

        @Override
        public ICancellationSignal enrollWithContext(HardwareAuthToken hat, byte enrollmentType, byte[] features, NativeHandle previewSurface, OperationContext context) {
            return startEnrollInternal();
        }

        @Override
        public ICancellationSignal enrollWithOptions(FaceEnrollOptions options) {
            return startEnrollInternal();
        }

        @Override
        public ICancellationSignal authenticate(long operationId) {
            return startAuthenticateInternal();
        }

        @Override
        public ICancellationSignal authenticateWithContext(long operationId, OperationContext context) {
            return startAuthenticateInternal();
        }

        @Override
        public ICancellationSignal detectInteraction() {
            return makeCancelSignal(-1);
        }

        @Override
        public ICancellationSignal detectInteractionWithContext(OperationContext context) {
            return makeCancelSignal(-1);
        }

        @Override
        public void enumerateEnrollments() {
            mWorkerHandler.post(() -> {
                List<Integer> ids = readIdsFromSystemIndex(mUserId);
                int[] arr = new int[ids.size()];
                for (int i = 0; i < ids.size(); i++) arr[i] = ids.get(i);
                Slog.i(TAG, "enumerateEnrollments user=" + mUserId + " count=" + arr.length);
                try { mCb.onEnrollmentsEnumerated(arr); } catch (RemoteException ignored) {}
            });
        }

        @Override
        public void removeEnrollments(int[] enrollmentIds) {
            mWorkerHandler.post(() -> {
                removeIdsFromSystemIndex(mUserId, enrollmentIds);
                IBinder r = ensureHelperBound();
                if (r != null) {
                    callRemove(r, mUserId, enrollmentIds);
                }
                Slog.i(TAG, "removeEnrollments user=" + mUserId + " n=" + (enrollmentIds != null ? enrollmentIds.length : 0));
                try { mCb.onEnrollmentsRemoved(enrollmentIds != null ? enrollmentIds : new int[0]); } catch (RemoteException ignored) {}
            });
        }

        @Override
        public void getFeatures() {
            mWorkerHandler.post(() -> {
                try { mCb.onFeaturesRetrieved(new byte[0]); } catch (RemoteException ignored) {}
            });
        }

        @Override
        public void setFeature(HardwareAuthToken hat, byte feature, boolean enabled) {
            mWorkerHandler.post(() -> {
                try { mCb.onFeatureSet(feature); } catch (RemoteException ignored) {}
            });
        }

        @Override
        public void getAuthenticatorId() {
            mWorkerHandler.post(() -> {
                try { mCb.onAuthenticatorIdRetrieved(1L); } catch (RemoteException ignored) {}
            });
        }

        @Override
        public void invalidateAuthenticatorId() {
            mWorkerHandler.post(() -> {
                try { mCb.onAuthenticatorIdInvalidated(1L); } catch (RemoteException ignored) {}
            });
        }

        @Override
        public void resetLockout(HardwareAuthToken hat) {
            mWorkerHandler.post(() -> {
                try { mCb.onLockoutCleared(); } catch (RemoteException ignored) {}
            });
        }

        @Override
        public void close() {
            synchronized (mOpLock) {
                mState = STATE_IDLE;
            }
            try { mCb.onSessionClosed(); } catch (RemoteException ignored) {}
        }

        @Override
        public void onContextChanged(OperationContext context) {
        }

        @Override
        public int getInterfaceVersion() {
            return 4;
        }

        @Override
        public String getInterfaceHash() {
            return "c43fbb9be4a662cc9ace640dba21cccdb84c6c21";
        }
    }
}
