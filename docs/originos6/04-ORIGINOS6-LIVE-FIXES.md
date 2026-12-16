# OriginOS 6 on pipa — initial Dec 9 live findings & static patches

> **Note:** For the current Dec 12 build status, staged APKs/JARs, P1/P2 fixes, 144 Hz fluidity, and deep-sleep patches, see [05-ORIGINOS6-PROGRESS-AND-NEXT.md](05-ORIGINOS6-PROGRESS-AND-NEXT.md).

Device under test: pipa `47768419`, OriginOS 6 donor (`DPD2345`, Android 16/SDK 36) booted via DSU.
Workspace: `c:\Users\Imtiaz\Desktop\Projetcs\Port Analysis Pipa`.

---

## 1. 144 Hz missing in Display settings

**Root cause (verified in donor `Settings.apk`):**
`com.vivo.settings.display.DisplayUtils.getMaximumFpsSupported()` returns
`SystemProperties.getInt("persist.vivo.phone.fps_max", 60)`.
The refresh-mode list entry `mode_hundred_forty_four` is only enabled when that value is high enough
(`ScreenRefreshModeToggleController.isSupport()`), so the donor's `persist.vivo.phone.fps_max=120`
clips the UI at 120 Hz even though:

- the pipa panel advertises `144.00002` Hz and `SurfaceFlinger` already runs at 144
  (`persist.sys.dfps.level=144`, `persist.sys.private_fps=144`), and
- `dumpsys display` reports `defaultModeId 2` = 144 Hz.

Live page confirmed: Display → Screen refresh rate shows only *Smart adaptation / 60 / 90 / 120 Hz*.

**Patch:**
- `patch_origin_build_prop()` (product): `persist.vivo.phone.fps_max=144`.
- `patch_init_scripts()`: always install `/product/etc/init/pipa_display_props.rc`
  ```rc
  on post-fs-data
      setprop persist.vivo.phone.fps_max 144
  on boot
      setprop persist.vivo.phone.fps_max 144
  ```
  This matters because `persist.*` values in `build.prop` are only defaults — an existing
  `/data/property` value (120) wins on later boots.

`adb shell setprop` cannot be used for live verification: the seller/user build denies writes to
`persist.vivo.phone.fps_max` (SELinux), and the DSU has no root.

---

## 2. "Fingerprint, face & password" entry missing (only "Security" shows)

**What exists already:** the whole page is present and functional.
`com.android.settings/.Settings$FingerpintAndFaceSettingsActivity`
(manifest: `label=@string/fingerprint_face_manage_title` = *"Fingerprint, face & password"*,
`FRAGMENT_CLASS=com.vivo.settings.VivoFingerpintAndFaceSettings`) launches by explicit component and
renders: **Password**, **Biometric recognition → Face**, **Smart Unlock**, **Privacy & app encryption**.

**Why the entry is hidden:** Vivo publishes a single *union biometric* tile
(`top_level_finger`, priority `-0xfd2` = `TileUtils.TYPE_FINGER`) and gates it with
`TileUtils.isUnionFingerOrFaceTileEnable()`:

```java
if (!VivoRomUtils.isOverSeas()) {              // ro.vivo.product.overseas = "no"  -> domestic branch
    if (priority != -0xfd2) return false;
    boolean finger = BiometricsUtils.isSupportFinger(ctx);
    boolean face   = BiometricsUtils.isSupportFaceAuth(ctx);
    if (face)        return "…Settings$FingerpintAndFaceSettingsActivity".equals(cls);
    else if (finger) return !"…Settings$FingerpintAndFaceSettingsActivity".equals(cls);
    return false;                               // <-- our case: neither
}
```

`BiometricsUtils.isSupportFaceUnlockRecognition()` = `hasSystemFeature("android.hardware.biometrics.face")`
**or** `hasSystemFeature("vendor.vivo.hardware.biometrics.face")`, and
`isSupportFaceAuth()` = that **and** `persist.sys.vivo.face.assistant != "1"`.

The donor vivo **Pad3** declares *no* biometric features at all
(`/system/etc/permissions/vivo-feature-tablet.xml` only carries `com.vivo.common.permissions.support.pad`;
`pm list features` has no `fingerprint`/`face`). So on the stock donor the union tile is hidden too —
this is not a port regression, it is the tablet SKU's configuration.

**Patch:** `enable_vivo_face_features()` writes
`/product/etc/permissions/pipa_face_feature.xml`:

```xml
<permissions>
    <feature name="vendor.vivo.hardware.biometrics.face" />
</permissions>
```

plus `persist.sys.vivo.face.assistant=0` in product `build.prop`.

The *vendor* feature is used deliberately: it is the flag Vivo's own checks read, while the Android
framework never starts looking for a `android.hardware.biometrics.face` HAL that does not exist.

**Caveat — face enrollment is still not functional.**
Neither pipa's vendor image nor the donor carry a face HAL/provider
(`_pipa_vendor_full` has only `libFace3D*` / `libXMFaceFocus.so`, i.e. camera-side face focus;
donor vendor is intentionally not shipped). `com.vivo.faceunlock` crashes on
`FaceManager == null` (`live_crash.txt`). Until a face provider exists, the restored page gives:
working **Password/PIN/pattern** + a **Face** row that still cannot enroll. Password itself lives in
the AOSP `ChooseLock*` flow and does not depend on biometrics.

Static verification chain (all in the staged decode):
`TileUtils.isItemEnabled` → `isUnionFingerOrFaceTileEnable` → `BiometricsUtils.isSupportFaceAuth`
→ `isSupportFaceUnlockRecognition` → `hasSystemFeature("vendor.vivo.hardware.biometrics.face")`.

---

## 3. Origin camera does not launch (fixed: pipa HyperOS 3 camera shipped)

Symptom: tapping the vivo camera shows a black page with the status bar; the process is killed after
~15 s. `dumpsys media.camera` is healthy (4 devices, `legacy/0` v2.5 + `device@3.5`), so the **pipa HAL
is fine** - the problem is the app.

Root cause (from ANR/dropbox evidence):

- `com.android.camera` (VivoCamera, `/system/app/VivoCamera`) never finishes startup:
  `am_anr ... failed to complete startup`, `WaitTime: 15238`, `LaunchState: UNKNOWN`, no Java stack
  (the process is already gone when AMS dumps traces).
- The vivo cameraserver hooks every `com.android.camera` connect into vivo's own provider:
  `VCE_VivoDevice: registVivoDevice: aidlService mVivoCameraProvider 0x0`,
  `Waiting for service 'vendor.vivo.hardware.vivocameraprovider.IVivoCameraProvider/default'`,
  `AidlVivoCameraDeviceClient: IsVivoCamera:isVivoApp=1`.
- pipa ships no `vivocameraprovider`, so the block is permanent; the app never reaches `onCreate`.

Fix: replace the vivo app with the **pipa HyperOS 3 camera** (`MiuiCamera`, same package
`com.android.camera`), which talks plain Camera2 to pipa's own vendor HAL and already has the Xiaomi
HALs it expects (`misys`, `campostproc`, `bgservice`, `quickcamera`).

Implementation (`install_pipa_camera` / `patch_camera_launcher_shortcut` in
`scripts/originos6/port_pipa_originos6.py`):

- VivoCamera is moved out of the donor system image into `donor/_removed/VivoCamera` (only one APK can
  own the `com.android.camera` package; the move keeps the stock app recoverable, no mass trimming).
- `extras_originos6/camera/MiuiCamera.apk` (HyperOS 3 build, version 5.1.001260.0) is installed at
  `/product/priv-app/MiuiCamera/MiuiCamera.apk`.
- Why this build: the stock HyperOS APK links `miui.*` classes that only exist in the MIUI
  `framework.jar` (it works on `work/output_port` because that port keeps the HyperOS framework). The
  shipped APK has those 8 classes (`PreloadedAppPolicy`, `NestedScrollingParent(2/3)`,
  `DisplayFeatureManager`, `SecurityManager`, `CrossUserUtils`, `HapticFeedbackUtil`) inlined in
  `classes8.dex` with real implementations, is re-signed with `pipa_release.jks` (registered as a
  platform signer by `patch_mac_permissions`), and has **zero** external `miui`/`com.miui` type
  references - verified by dex parsing.
- `libcamera_algoup_jni.xiaomi.so` + `libcamera_mianode_jni.xiaomi.so` (from the pipa stock
  `/system_ext/lib64`, missing from the vivo donor) are copied to `/system_ext/lib64` and listed in
  `/system_ext/etc/public.libraries-miuicamera.txt` so the app namespace can dlopen them.
- `/product/etc/permissions/privapp-permissions-com.android.camera.xml` grants the privileged camera
  permissions (`SYSTEM_CAMERA`, `WRITE_SECURE_SETTINGS`, ...; MediaTek-only entry dropped).
- `/product/etc/default-permissions/default-permissions-pipa-camera.xml` pre-grants the runtime
  permissions (`CAMERA`, `RECORD_AUDIO`, media read, location) so the camera opens on first tap.
- `preconfig.xml` / `scene_preconfig.xml` / `extra_drawer_preconfig.xml` (both `/system/etc/launcher`
  and `/system/oem/etc/launcher`) are retargeted from `com.android.camera.CameraActivity` /
  `.CameraLauncher` to the HyperOS launcher activity `com.android.camera.Camera`.

Static checks done: all `<uses-native-library>` entries are `required="false"` (missing Xiaomi-only
libs cannot block package scan), `targetSdk=33`, `extractNativeLibs=false` with all 35 `.so` stored and
page-aligned, `apksigner verify` OK, `reconcile_configs` generates the `fs_config`/`file_contexts`
entries for every new file.

Remaining risk after a real boot: the camera is platform-signed under OriginOS SELinux and may be
denied a Xiaomi vendor HAL it uses for advanced modes (post-processing / AI). Base Camera2 photo and
video do not depend on those. Verify on first boot with `logcat | grep -i camera` and
`dumpsys media.camera`.

## 4. Smart Sidebar (fixed: back-gesture long-press enabled)

Vivo gates the Smart Sidebar back-gesture long-press pane on `FtFeature.isFeatureSupport(...)`. The
same mechanism that previously returned `false` for `vivo.software.freeform` was already fixed
(see §1). The remaining pane requires its own feature flag.

Root cause: `FtFeature.isFeatureSupport("vivo.software.sidebar")` reads the cached feature map from
`VivoConfigStorePropertyHelper.hasVivoFeature()`, which constructs the key `ro.vivo.software.sidebar:1`
from SystemProperties (`ro.vendor.*`). On a stock OriginOS / OriginOS‑ported pipa this property is absent,
so the check returns `0` (false) and the back‑gesture long‑press sidebar never appears.

Fix: add the property in `scripts/originos6/port_pipa_originos6.py` via `set_prop()` (line ~95):

```python
lines = set_prop(lines, "ro.vivo.software.sidebar", "1")
```

This writes `ro.vivo.software.sidebar=1` into the product `build.prop`. At boot, `VivoConfigStorePropertyHelper`
will find the property and populate the feature map, causing `FtFeature.isFeatureSupport()` to return `true`
for the sidebar key. The back‑gesture long‑press pane in `VivoSmartMultiWindow` then becomes available,
alongside the already‑enabled `navigation_gesture_on=2` / `navigation_gesture_slide_back=1` live values.

No config-file (`vivo_config.ini`) changes are needed — the `ro.vendor.*` property path is the sole gate.
