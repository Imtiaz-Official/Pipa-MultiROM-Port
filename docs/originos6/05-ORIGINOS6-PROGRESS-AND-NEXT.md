# OriginOS 6 (`DPD2345` / Android 16) on Xiaomi Pad 6 (`pipa`) — Progress, Issues & Fixes

Updated: 2026-12-12  
Device: Xiaomi Pad 6 (`pipa`, `sm8250`, ADB serial `47768419`)  
Donor: Vivo `DPD2345` (`DPD2345_A_16.2.12.1.W10`, OriginOS 6, Android 16 / SDK 36)  
Build scripts:
- Framework JAR patcher: [`scripts/originos6/patch_originos6_jars.py`](file:///c:/Users/Imtiaz/Desktop/Projetcs/Port%20Analysis%20Pipa/scripts/originos6/patch_originos6_jars.py)
- ROM / DSU packer: [`scripts/originos6/port_pipa_originos6.py`](file:///c:/Users/Imtiaz/Desktop/Projetcs/Port%20Analysis%20Pipa/scripts/originos6/port_pipa_originos6.py)
- Face bridge builders: [`build_pipaface_apk.py`](file:///c:/Users/Imtiaz/Desktop/Projetcs/Port%20Analysis%20Pipa/work/originos6_stage/_pipaface_build/build_pipaface_apk.py), [`build_pipaface_hal.py`](file:///c:/Users/Imtiaz/Desktop/Projetcs/Port%20Analysis%20Pipa/work/originos6_stage/_pipaface_build/build_pipaface_hal.py)

Current staged framework JARs (`2026-12-12`):
- `work/extras_originos6/services.jar` (`34,500,747` B)
- `work/extras_originos6/vivo-services.jar` (`18,618,824` B)
- Last packed DSU zip on disk (`2026-12-10` prior to Dec 11–12 updates): `work/dsu_port_originos6.zip` (`10,528,469,492` B) — **rebuild required** (without `--trim-dsu`) to include §3 below.

---

## 1. What Has Been Fixed & Verified Live on DSU Boots

### A. SystemUI Stability
- **Issue:** Lock screen flickered / crashed repeatedly (`Lock screen program error`) due to `UmetripSdk` (`libumejni.so`) signature-check `SIGKILL`s.
- **Fix:** Bypassed `UmetripSdk.init` and `UmetripWrapper.init` in `SystemUI.apk` (`55,967,071` B).
- **Verified:** `com.android.systemui` held constant PID `2828` on fresh DSU boot with zero exit entries in `dumpsys activity exit-info com.android.systemui` and no lockscreen flicker.

### B. Edge Back Gesture & Smart Sidebar (`UpSlide.apk`, `21,380,276` B)
- **Issue:** Side-edge back gesture was broken.
- **Fix:** Patched `BackGestureProcessor` in `UpSlide.apk` (`BackGestureProcessor.D = 0`) and retained `ro.vivo.software.sidebar=1`.
- **Verified:** Left- and right-edge swipes returned from `Settings$VivoWifiSettingsActivity` to `com.bbk.launcher2/.Launcher`; long-press edge swipe opened Smart Sidebar (`DockPanel`).

### C. Google Basic Services ON by Default (`vivo-services.jar`, `18,618,832` B)
- **Issue:** CN GMS apps defaulted to disabled.
- **Fix:** Patched `VivoPmsImpl.disableCnGmsAppsIfNeed()` (early `return-void`) and set `persist.vivo.disable.cngms=no` in product `build.prop` and `pipa_display_props.rc`.
- **Verified:** `getprop persist.vivo.disable.cngms` → `no`; `pm list packages -d` matched zero Google/Vending/GMS packages (`NONE_DISABLED`); Google Play Store (`com.android.vending/.AssetBrowserActivity`) launched cleanly.

### D. HyperOS 2 Non-Leica MiuiCamera (`5.1.001260.0`, `199,056,948` B)
- **Fix:** Replaced Leica `MiuiCamera` (`6.0.001240.1`) with non-Leica `MiuiCamera` `5.1.001260.0` at `/product/priv-app/MiuiCamera/MiuiCamera.apk` with pre-granted runtime permissions.
  1. **Startup picture-size `null` error (`"无法连接到相机"`):** Updated [`c.smali`](file:///c:/Users/Imtiaz/Desktop/Projetcs/Port%20Analysis%20Pipa/work/originos6_stage/_cam51_smali/smali_classes4/d/o/i/b/c.smali) (`CameraConstructCompat.b`) for Android 16 / SDK 36 to invoke the 21-parameter `StreamConfigurationMap` constructor (`v5 = 0x15`).
  2. **Shutter `SIGSEGV` in `/vendor/lib64/libmialgoengine.so` (`MiaBufferManager::GetCPUAddress`):** Forced `Gi()Z` to return `0` in [`r7.smali`](file:///c:/Users/Imtiaz/Desktop/Projetcs/Port%20Analysis%20Pipa/work/originos6_stage/_cam51_smali/smali_classes2/d/d/a/t6/r7.smali) (`Camera2Module`) and [`e8.smali`](file:///c:/Users/Imtiaz/Desktop/Projetcs/Port%20Analysis%20Pipa/work/originos6_stage/_cam51_smali/smali_classes2/d/d/a/t6/e8.smali) (`SuperMoonModule`) for direct HAL JPEG capture.
- **Verified:** Captured rear photo, front photo, and video cleanly with zero crashes (`dumpsys activity exit-info com.android.camera`). *(Diagnostic note: avoid `adb shell dumpsys media.camera` during camera tests, as `ICameraProvider::debug` restarts `pipa`'s `provider@2.4` daemon.)*

### E. Gboard Default Keyboard & Removal of Chinese IMEs (`services.jar`)
- **Fix:** Installed Gboard at `/product/app/Gboard` (`+14 arm64 native libs`), removed `/system/priv-app/JoviIme` and `/system/priv-app/Baidu`, and replaced hardcoded default IME references in `services.jar` (`InputMethodManagerService.smali`).
- **Verified:** `ime list -s` and `settings get secure default_input_method` both returned `com.google.android.inputmethod.latin/com.android.inputmethod.latin.LatinIME`; Gboard popped up cleanly on Settings search input.

### F. Device Identity, Processor UI & English First-Boot Locale
- **Verified:** `getprop ro.product.model` → `Xiaomi Pad 6`; Settings → About tablet (`OriginDeviceSettingsActivity`) rendered **`Xiaomi Pad 6`** and **`3.2 GHz Snapdragon 870 Octa-core`**; fresh DSU SetupWizard booted cleanly in **`English`**.
- Static display props confirmed: `persist.vivo.phone.fps_max=144`, `ro.vivo.software.sidebar=1`.

### G. Software 2D RGB Face Unlock Bridge (`PipaFaceHal` + `PipaFaceService` / Megvii Face++)
- **Architecture:** Built a complete system-to-app bridge so OriginOS's stock biometric UI (`com.vivo.faceunlock` + `com.vivo.faceui` + Keyguard) operates without a vendor Face AIDL/HIDL HAL on `pipa`:
  - Framework side ([`PipaFaceHal.java`](file:///c:/Users/Imtiaz/Desktop/Projetcs/Port%20Analysis%20Pipa/work/originos6_stage/_pipaface_build/hal_src/src/com/pipa/face/PipaFaceHal.java) inside [`services.jar`](file:///c:/Users/Imtiaz/Desktop/Projetcs/Port%20Analysis%20Pipa/work/extras_originos6/services.jar), `34,498,107` B): Implements `IFace` / `ISession` (`SensorStrength = 0`, `CONVENIENCE`) + Vivo `ISessionExt`, duplicates `0x713b8` (`463,800` B) Ashmem FDs from `VivoFaceServiceImpl.getShareMemoryFd(0x713b8, "android")`, and talks over Binder to `com.pipa.facehal.FaceHalService`.
  - Helper service ([`PipaFaceService.apk`](file:///c:/Users/Imtiaz/Desktop/Projetcs/Port%20Analysis%20Pipa/work/extras_originos6/PipaFaceService.apk) at `/product/priv-app/PipaFaceService`): Runs as `platform`-signed `priv-app` (`com.pipa.facehal`) using Device-Encrypted (Direct Boot) storage and pure-C Ashmem reader [`pipa_shm_jni.c`](file:///c:/Users/Imtiaz/Desktop/Projetcs/Port%20Analysis%20Pipa/work/originos6_stage/_pipaface_build/native/pipa_shm_jni.c).

- **Verified live on latest DSU boot (`DPD2345_A_16.2.12.1.W10`):**
  - `dumpsys biometric`: `ID(0), oemStrength: 4095, updatedStrength: 4095, modality 8, state: 0`
  - `dumpsys face`: `service: "FaceProvider\/virtual"`, `prints: [{"id":0,"count":1,"accept":2,"reject":1,...}]`, `HAL deaths since last reboot: 0`
  - `dumpsys activity service com.pipa.facehal/.FaceHalService`: `PipaFaceHalService (Megvii Face++)`, `ver=2.0.70.544`, `ids=[1]`, `featureBytes=200040`, `minMatchScore=68`.
  - No-face enrollment test: 50 consecutive `mgRc=5` (`NO_FACE`) frames rejected cleanly and timed out with `"Failed to enroll"` (`count: 0`, zero false registrations).
  - Live enrollment + Keyguard unlock test: completed past 100% (`count: 1`), unlocked in `564 ms` (`score=92, live=2`) and `1866 ms` (`score=93, live=1`), and rejected spoof/failed attempts (`Reject Count: 1` at `2482 ms`; spoof frames caught with `mgRc=14`, `live=95–96`).

### H. Media Volume Control & Audio Policy Engine Curves (`libaudiopolicycomponents.so` + `libaudiopolicyenginedefault.so`)
- **Issue:** Media volume slider had no effect — audio played at full `0.000 dB` even at volume `0` (`STREAM_MUSIC`), affecting Ludo, YouTube, and all media streams.
- **Fixes in [`patch_audio_policy_config`](file:///c:/Users/Imtiaz/Desktop/Projetcs/Port%20Analysis%20Pipa/scripts/originos6/port_pipa_originos6.py#L741):**
  1. Cleaned `pipa`'s `/vendor/etc/audio/audio_policy_configuration.xml` (removed Xiaomi-custom `virtual_deep_buffer`, `Multiroute`, `AUDIO_CHANNEL_IN_7POINT1`, etc.) to `/system/etc/audio_policy_configuration/audio_policy_configuration.xml` and redirected `/vendor/etc/audio_policy_configuration` → `/system/etc/audio_policy_configuration` in both `libaudiopolicycomponents.so` and `libaudiopolicyenginedefault.so` (`lib` and `lib64`).
  2. Bypassed Vivo's custom `"AUDIO_STREAM_"` `<volumeGroup>` name filter in `lib64/libaudiopolicyenginedefault.so` (`EngineBase::processParsingResult` `@0x28228`: `cmp x8, #0xd` → `b #0x28284`) so all 12 standard `VolumeGroup`s in `/vendor/etc/audio_policy_engine_stream_volumes.xml` (`voice_call`, `system`, `ring`, `music [0..150]`, `assistant`, `alarm`, `notification`, `bluetooth_sco`, `enforced_audible`, `dtmf`, `tts`, `accessibility`) register with their `DEVICE_CATEGORY_*` curves.
- **Verified live on `47768419` (`DPD2345_A_16.2.12.1.W10`):**
  - `dumpsys media.audio_policy`: `Config source: /system/etc/audio_policy_configuration/audio_policy_configuration.xml`; `-music (id: 4)` `[00..150]` shows populated `DEVICE_CATEGORY_SPEAKER` (`-5978..0 mB`) and `DEVICE_CATEGORY_HEADSET` (`-5800..0 mB`) curves.
  - Volume sweep with `cmd audio set-volume 3 <idx>`:
    - `0`: `Volume: -758.000`, `PortVol dB: -inf`, `PortMuted: true`
    - `75`: `Volume: -8.920`, `PortVol dB: -18`, `PortMuted: false`
    - `150`: `Volume: 0.000`, `PortVol dB: 0`, `PortMuted: false`

### I. Persistent Dolby Atmos (`PipaDolby` + Default Quick Settings Tile)
- **Implementation ([`build_pipadolby_apk.py`](file:///c:/Users/Imtiaz/Desktop/Projetcs/Port%20Analysis%20Pipa/work/originos6_stage/_pipadolby_build/build_pipadolby_apk.py), [`DolbyEngine.java`](file:///c:/Users/Imtiaz/Desktop/Projetcs/Port%20Analysis%20Pipa/work/originos6_stage/_pipadolby_build/apk_src/src/com/pipa/dolby/DolbyEngine.java), [`install_pipa_dolby`](file:///c:/Users/Imtiaz/Desktop/Projetcs/Port%20Analysis%20Pipa/scripts/originos6/port_pipa_originos6.py#L466-L501)):**
  - Built standalone `PipaDolby.apk` (`com.pipa.dolby`, `android:persistent="true"`, `/product/priv-app/PipaDolby`) with UI (`DolbyActivity`), Direct-Boot persistence (`BootReceiver` + `DolbyApplication` surviving Vivo's 14 s `audioserver` restart), Quick Settings tile (`DolbyTileService`), 4 DAX profiles (`Dynamic`, `Movie`, `Music`, `Custom`), 4 enhancements (`Dialogue Enhancer`, `Volume Leveler`, `Surround Virtualizer`, `Bass Enhancer`), and 6 GEQ presets driving `libhwdap.so` (`9d4921da-8225-4f29-aefa-39537a04bcaa`) on session `0` + `AudioManager.setParameters("dolby_mode=...")`.
  - Built static RRO overlays `PipaDolbyQsOverlay_SystemUI.apk` and `PipaDolbyQsOverlay_SystemUIPlugin.apk` (`priority="9999"`) adding `custom(com.pipa.dolby/.DolbyTileService)` to default Control Center / Quick Settings tile lists (`vivo_quick_settings_tiles_default`, `quick_settings_tiles_default`).
- **Verified live on fresh DSU boot (`OriginOS 6`):**
  - `pidof com.pipa.dolby` → `4497` (`DAP_offload`, `Session 00000`, `Enabled = y`, `Ctrl = yes`).
  - `cmd overlay list`: `[x] com.pipa.dolby.qs.systemuiplugin` and `[x] com.pipa.dolby.qs.systemui`.
  - `dumpsys activity service com.android.systemui`: `VivoCustomTile` `spec=custom(com.pipa.dolby/.DolbyTileService)`, `label=Dolby Atmos` loaded automatically in `VivoSuperQSTileHost` and `QSTileHost`; toggling via `cmd statusbar click-tile` switches `DAP_offload` `Enabled` between `n` and `y`.

### J. SystemUI Bluetooth Crash-Loop Fix & Requested Debloat
- **SystemUI Bluetooth `RescueParty` fix ([`grant_systemui_default_permissions`](file:///c:/Users/Imtiaz/Desktop/Projetcs/Port%20Analysis%20Pipa/scripts/originos6/port_pipa_originos6.py#L538)):** Re-signing `SystemUI.apk` with `pipa_release.jks` excluded it from platform-key runtime auto-grants, causing `BluetoothAdapter.getBondedDevices()` to throw `SecurityException: Need android.permission.BLUETOOTH_CONNECT` when Bluetooth enabled and crash-loop `SystemUI` into `reboot,rescueparty`. Added `default-permissions-pipa-systemui.xml` pre-granting `BLUETOOTH_CONNECT`, `BLUETOOTH_SCAN`, `BLUETOOTH_ADVERTISE`, etc. **Verified:** `GRANTED_BY_DEFAULT` on boot, Bluetooth transitioned `ON` with `com.android.systemui` (`PID 3904`) completely stable and zero crash exits.
- **Debloat ([`debloat_pipa_apps`](file:///c:/Users/Imtiaz/Desktop/Projetcs/Port%20Analysis%20Pipa/scripts/originos6/port_pipa_originos6.py#L502)):** Removed **iVideo** (`/system/custom/app/VideoPlayer`), **WPS Office PC** (`/system/custom/app/WPSLauncher`), and **Email** (`/system/custom/priv-app/Email`) plus their overlays (`pm list packages` verified `NONE`).

---

## 2. Face Unlock & Port Issues Diagnosed and How Each Was Fixed

1. **`FaceService` NPE on `"virtual"` HAL (`mFaceSensors.size() == 0`):**
   - **Cause:** `FaceService.getDeclaredInstances()` appended `"virtual"`, causing `AuthService.lambda$registerFaceSensors$0` to call `FaceSensorConfigurations.getIFace(".../virtual")`. `ServiceManager.waitForService("...IVirtualHal/virtual")` returned `null` and threw an NPE on `vhal.getFaceHal()`.
   - **Fix ([`patch_originos6_jars.py`](file:///c:/Users/Imtiaz/Desktop/Projetcs/Port%20Analysis%20Pipa/scripts/originos6/patch_originos6_jars.py)):** Checked `"virtual".equals(...)` in `FaceService.lambda$new$2` and `FaceProvider.getHalInstance` and instantiated `PipaFaceHal.getInstance(context)` before calling `FaceSensorConfigurations.getIFace(...)`.

2. **`defaultHIDL` zero-length `SensorProps[0]` shadowing `virtual`:**
   - **Cause:** Because `config_biometric_sensors` was non-empty, `FaceSensorConfigurations.addHidlConfigs()` always added `"defaultHIDL" -> SensorProps[0]`. `FaceServiceWrapper.filterAvailableHalInstances` selected `"defaultHIDL"` instead of `"virtual"`, registering `0` sensors.
   - **Fix ([`patch_originos6_jars.py`](file:///c:/Users/Imtiaz/Desktop/Projetcs/Port%20Analysis%20Pipa/scripts/originos6/patch_originos6_jars.py)):** Replaced `filterAvailableHalInstances` so non-virtual candidates are only accepted when `props != null && props.length > 0`, otherwise returning `Pair("virtual", PipaFaceHal.getSensorPropsArray())`. Forced `resetLockoutRequiresChallenge = false` in `FaceServiceWrapper.getProviders` for `"virtual"` so `FaceProvider.initSensors` always uses `addAidlSensors`.

3. **Weak sibling/imposter discrimination & false-detection risk on initial TFLite (`BlazeFace + MobileFaceNet`) engine:**
   - **Cause:** The initial `blaze_face_short_range.tflite` (`0.65` confidence across all 4 rotations) + `mobilefacenet.tflite` (`MATCH_THRESHOLD = 0.56f`, `SAME_ENROLL_MIN_SIM = 0.30f`) backend lacked anti-spoofing and sibling discrimination — an un-enrolled sibling unlocked the enrolled template.
   - **Fix ([`FaceHalService.java`](file:///c:/Users/Imtiaz/Desktop/Projetcs/Port%20Analysis%20Pipa/work/originos6_stage/_pipaface_build/apk_src/src/com/pipa/facehal/FaceHalService.java), [`MegviiEncryptor.java`](file:///c:/Users/Imtiaz/Desktop/Projetcs/Port%20Analysis%20Pipa/work/originos6_stage/_pipaface_build/apk_src/src/com/pipa/facehal/MegviiEncryptor.java)):** Replaced the TFLite engine with **Megvii Face++** (`libFaceDetectCA.so`, `libmegface.so`, `libMegviiUnlock.so`, `libMegviiUnlock-jni-1.2.so`, `model_file`, `com.megvii.facepp.sdk.Lite`, sourced from `Danda420/FaceUnlock-camera2` / `RisingOS-Revived/android_packages_apps_FaceUnlock`). Added AES-256-GCM encrypted storage (`MegviiEncryptor`), Megvii multi-frame enrollment quality checks, `live = true` liveness detection, an extra `scores[2] >= 68` gate (tunable via `persist.sys.pipa.face_score`), full native RAM/disk template purge (`deleteFeature` + `feature*`/`restore_*` removal + `lite.release()`), and `TX_STOP_AUTH` cleanup.

4. **`UnsatisfiedLinkError: dlopen failed: library "libc++_shared.so" not found` in `product-clns-9`:**
   - **Cause:** Compiling the Ashmem reader as C++ (`pipa_shm_jni.cpp`) linked `libc++_shared.so`, crashing `com.pipa.facehal` on the first camera frame.
   - **Fix ([`pipa_shm_jni.c`](file:///c:/Users/Imtiaz/Desktop/Projetcs/Port%20Analysis%20Pipa/work/originos6_stage/_pipaface_build/native/pipa_shm_jni.c), [`port_pipa_originos6.py`](file:///c:/Users/Imtiaz/Desktop/Projetcs/Port%20Analysis%20Pipa/scripts/originos6/port_pipa_originos6.py#L449-L454)):** Rewrote the JNI helper in pure C (`libdl.so` + `libc.so` only) compiled with `aarch64-linux-android31-clang.cmd` and 16 KB ELF alignment, and updated `install_pipa_face_service()` to wipe stale `.so` files from `/product/priv-app/PipaFaceService/lib/arm64`.

5. **`EnrollActivity2` stuck at `100%` without advancing to the OK screen:**
   - **Cause:** Vivo's `EnrollPresenterBase.onEnrollmentProgress()` calculates `p1 = 5 - remaining` and only invokes `onEnrollmentComplete(5)` → `refreshEnrollComplete()` when `mCurEnrollProgress == 4` (`remaining == 1`) immediately before `remaining == 0` arrives. When Megvii finished early at `step=2` or `step=3`, jumping directly to `remaining=0` skipped `mCurEnrollProgress == 4`.
   - **Fix ([`PipaFaceHal.java`](file:///c:/Users/Imtiaz/Desktop/Projetcs/Port%20Analysis%20Pipa/work/originos6_stage/_pipaface_build/hal_src/src/com/pipa/face/PipaFaceHal.java#L639-L699)):** Added `mEnrollBackendDone` in `SessionImpl` so once Megvii finishes (`H_ENROLL_DONE`), `PipaFaceHal` continues emitting `4 → 3 → 2 → 1 → 0` sequentially at `ENROLL_STEP_MIN_INTERVAL_MS` (`180 ms`) intervals.

6. **Audio policy fallback & empty `VolumeCurves` (stuck at `0.000 dB` regardless of volume slider):**
   - **Cause:** Two separate issues: (a) Xiaomi's `/vendor/etc/audio/audio_policy_configuration.xml` contained custom tokens unsupported by Vivo's `libaudiopolicycomponents.so`, forcing `AudioPolicyConfig::setDefault()`; and (b) `EngineBase::processParsingResult()` in Vivo's `lib64/libaudiopolicyenginedefault.so` ignored every `<volumeGroup>` whose `<name>` lacked `"AUDIO_STREAM_"`, discarding all 12 groups from `pipa`'s `/vendor/etc/audio_policy_engine_stream_volumes.xml` and creating empty `0.000 dB` fallback groups.
   - **Fix ([`port_pipa_originos6.py`](file:///c:/Users/Imtiaz/Desktop/Projetcs/Port%20Analysis%20Pipa/scripts/originos6/port_pipa_originos6.py#L644-L742)):** Cleaned `audio_policy_configuration.xml` under `/system/etc/audio_policy_configuration/`, redirected both `libaudiopolicycomponents.so` and `libaudiopolicyenginedefault.so`, and bypassed the `"AUDIO_STREAM_"` filter `@0x28228` in `lib64/libaudiopolicyenginedefault.so`.

---

## 3. Staged & Rebuilt Updates Since Dec 10 (Ready for Next DSU Build)

All patches below are already integrated into `scripts/originos6/patch_originos6_jars.py`, `scripts/originos6/port_pipa_originos6.py`, `work/extras_originos6/*.apk`, `work/extras_originos6/en_overlays/*.apk`, and the freshly rebuilt framework JARs (`services.jar` `34,500,747` B; `vivo-services.jar` `18,618,824` B).

### K. Brightness Slider Range & Hardware Backlight Mapping
- **Fix ([`patch_originos6_jars.py`](file:///c:/Users/Imtiaz/Desktop/Projetcs/Port%20Analysis%20Pipa/scripts/originos6/patch_originos6_jars.py#L920-L1115), [`port_pipa_originos6.py`](file:///c:/Users/Imtiaz/Desktop/Projetcs/Port%20Analysis%20Pipa/scripts/originos6/port_pipa_originos6.py#L1338-L1343)):**
  - `VivoLightImplImpl.setHardwareBrightness(IFI)V`: emits standard AOSP linear `0xffLLLLLL` ARGB for `lights.kona.so`.
  - `LocalDisplayAdapter$BacklightAdapter`: bypasses donor Vivo Pad 3 `algo2LcmFloatForId` curve compression.
  - `DisplayPowerController`: fixes `saveBrightnessInfo` `stateMin` default (`0.0f`) and syncs `mCachedBrightnessInfo` after `animateScreenBrightnessImpl`.
  - `display_id_*.xml`: sets `<highBrightnessMode enabled="false">` to unlock the full `1.0` brightness range.

### L. Double Tap to Wake (DT2W) & Double Tap to Sleep (DT2S)
- **Fix ([`patch_originos6_jars.py`](file:///c:/Users/Imtiaz/Desktop/Projetcs/Port%20Analysis%20Pipa/scripts/originos6/patch_originos6_jars.py#L1130-L1203), `PipaHalBridge.smali`):**
  - `PowerManagerService.smali`: invokes `PipaHalBridge.initDefaultTapGestures(Context)` once (`double_tap_to_wake=1`, `bbk_smart_wakeup=1`, `com.android.systemui.double_tap_to_sleep=1`, `vivo_dblclick_to_off_screen=1`).
  - `PipaHalBridge.setDoubleTapWake(Z)`: bridges via `vendor.xiaomi.hardware.touchfeature@1.0::ITouchFeature`.
  - `TouchScreenService.smali`: bridges `SetNativeGesturesSwitchState` (`0x100`) → `ITouchFeature` DT2W.

### M. PipaDolby UI + Volume Key Stepping + Camera/Screenshot Fixes
- **PipaDolby (`work/extras_originos6/PipaDolby.apk`, `37,421` B):** Upgraded Material 3 tablet/floating-window layout and session-`0` `libhwdap.so` engine; dropped `LunarisDolby` and removed its `NotificationManagerService` listener grant.
- **Volume Button Stepping (`VivoAudioServiceExtension.smali`):** Patched `getIndexStepForDeltaVol(IILjava/lang/String;)I` for 10-step button increments (15 presses across `0..150`) while keeping the 150-step slider.
- **3-Finger Screenshot / SmartShot Crash (`ThreeFingerGesture.smali`, `WindowManagerService.smali`):** Guarded SmartShot start/`pilferPointersFromMonitor` and blocked `requestTouchFromGestureOrMonitor` from calling `InputManagerService.transferTouchGesture` (prevents `libinputflinger.so` `SIGABRT` soft-reboots).
- **Camera Preview & Binder Hang ([`patch_cameraserver_binder_hang`](file:///c:/Users/Imtiaz/Desktop/Projetcs/Port%20Analysis%20Pipa/scripts/originos6/port_pipa_originos6.py#L720-L801), `VivoGallery.apk` `91,788,516` B):** Bypassed blocking `IVivoCameraProvider` waits across `cameraserver`, `libcameraservice.so`, `libvivocameraservice.so`, and `libvivo.pap.vivocameraprovider.client.so`, and staged updated `VivoGallery.apk` for in-camera preview launch.

### N. P1 Hardware, Power Key / Assistant, USB MTP Default, Battery & OTA Blocking
- **Long-Press Power → Assistant ([`patch_originos6_jars.py`](file:///c:/Users/Imtiaz/Desktop/Projetcs/Port%20Analysis%20Pipa/scripts/originos6/patch_originos6_jars.py#L283-L300), `VivoInputPolicy.smali`, `PipaHalBridge.smali`):** Skipped `MSG_KEY_LONG_PRESS_FOR_JOVI` in `SingleKeyGestureDetector`, disabled `startJoviVoiceByPowerKey()` in `VivoInputPolicy`, seeded `power_button_long_press=5` and Google Assistant defaults, and added `com.google.android.feature.CONTEXTUAL_SEARCH` ([`enable_pipa_contextual_search`](file:///c:/Users/Imtiaz/Desktop/Projetcs/Port%20Analysis%20Pipa/scripts/originos6/port_pipa_originos6.py#L1033-L1045)).
- **Default USB Mode → MTP (`UsbDeviceManager$UsbHandler.smali` + `init.usb.configfs.rc`):** Defaults unlocked USB configuration (`usb-screen-unlocked-config-%d`) to `"mtp"` alongside `mtp`/`ptp` configfs gadget triggers.
- **Battery Charge Limit & Telemetry Guard (`BatteryService.smali`):** Forced `getCurrentLastModeStatus() = 0`, preserved real `uA`/`uV` while zeroing bogus Vivo telemetry bitfields, and wired `PipaHalBridge.updateChargeLimit`.
- **OTA / COTA Blocking ([`patch_origin_build_prop`](file:///c:/Users/Imtiaz/Desktop/Projetcs/Port%20Analysis%20Pipa/scripts/originos6/port_pipa_originos6.py#L84-L87)):** Set `ro.vivo.dyn.support=no`, `ro.vivo.cota.enable=0`, `ro.sys.vivo.otaPackageEnablePostinstall=false`, `ro.sys.vivo.otaEnablePostinstall=false`.

### O. P2 UI Polish, Localization, AiTranslate & Launcher `8X5` + Blurred Drawer
- **Staged & Integrated in [`install_patched_apps_and_gms`](file:///c:/Users/Imtiaz/Desktop/Projetcs/Port%20Analysis%20Pipa/scripts/originos6/port_pipa_originos6.py#L1060-L1091):**
  - `BBKLauncher2.apk` (`53,974,969` B): Added `8X5` (`layoutType=9`) grid option with 96dp pill sizing (`o3/a.smali`, `k3/c.smali`, `LayoutSwitchBottomView.smali`) and fixed `:cond_transparent_ret:` in `DrawerContainerView.smali`.
  - `VivoCalendar.apk` (`37,436,603` B) + `en_overlays/PipaEn_VivoCalendar.apk` (`41,304` B) & `PipaEn_WidgetCalendar.apk` (`20,824` B): Translated 76 holidays & 5 categories in `assets/holidayInfos.json`, bumped `HolidayDBOpenHelper`, stubbed `com/bbk/calendar/o.o(Boolean)`, and overlaid remaining CJK strings.
  - `SystemUIPlugin.apk` (`101,507,038` B), `VivoAssistant.apk` (`44,449,772` B), `AiTranslateBase.apk` (`22,793,823` B), and `AiTranslate.apk` (`24,893,479` B) staged and verified (`apksigner verify --verbose` OK).

### P. UI Smoothness, Consistent 144 Hz & Auto/Deep Sleep
- **Refresh Rate & SurfaceFlinger Fluidity ([`port_pipa_originos6.py`](file:///c:/Users/Imtiaz/Desktop/Projetcs/Port%20Analysis%20Pipa/scripts/originos6/port_pipa_originos6.py#L88-L130), [`patch_originos6_jars.py`](file:///c:/Users/Imtiaz/Desktop/Projetcs/Port%20Analysis%20Pipa/scripts/originos6/patch_originos6_jars.py#L412-L535)):**
  - Enforced `ro.vendor.display.default_fps=144`, `ro.vendor.fps.switch.default=false`, `ro.surface_flinger.use_content_detection_for_refresh_rate=false`, `ro.surface_flinger.set_touch_timer_ms=4000`, `ro.surface_flinger.set_idle_timer_ms=4000`, `debug.sf.set_idle_timer_ms=4000`, `ro.surface_flinger.game_default_frame_rate_override=144`, `ro.surface_flinger.enable_frame_rate_override=false`, and `debug.sf.latch_unsignaled=1` in `/product/etc/build.prop` (highest priority under `ro.product.property_source_order=product,system,system_ext,vendor,odm`), `/system/build.prop`, and `pipa_display_props.rc`.
  - `WindowRequestManager$WindowRequest.smali`: Blocked XML `reqFps`, `touchMinFps`, and `touchMaxFps` `< 120` Hz (`0x78`) in Smart mode (`p4 == 1`), stopping rules like `windowMinFps:com.vivo.hiboard/HiBoard|60`.
  - `PhysicalDisplay.needAdjusterFpsByWindowOrientation` → returns `false` (disables `AdjustFpsByWindowOrientation -> 60` on landscape tablet windows).
  - `GlobalConfigs$UserSettingObserver.updateRefreshRateMode`: changed unset `vivo_screen_refresh_rate_mode` fallback from `1` → `144` (`0x90`).
- **Auto Sleep & Deep Suspend ([`port_pipa_originos6.py`](file:///c:/Users/Imtiaz/Desktop/Projetcs/Port%20Analysis%20Pipa/scripts/originos6/port_pipa_originos6.py#L286-L300), [`patch_originos6_jars.py`](file:///c:/Users/Imtiaz/Desktop/Projetcs/Port%20Analysis%20Pipa/scripts/originos6/patch_originos6_jars.py#L1360-L1416)):**
  - `PipaHalBridge.smali` (`pipa_p2_defaults_v1`): resets `stay_on_while_plugged_in=0` once and seeds `vivo_screen_refresh_rate_mode=144` if unset.
  - `AnyMotionDetector.smali`: capped `WAKELOCK_TIMEOUT_MILLIS` (`0x7530L` / 30 s → `0x2710L` / 10 s) and `STALE_MEASUREMENT_TIMEOUT_MILLIS` (`0x1d4c0` / 120 s → `0x3a98` / 15 s) to stop >2 min Doze motion wake locks.
  - `/init.vivo.rc` & `product`: disabled `sys.mdlog.*` / `sys.nimdlog.*` (`diag_mdlog`, `diag_dci_sample_vendor`) triggers and set `debug.sensors.diag_buffer_log=false` to eliminate `Abort: Last active Wakeup Source: DIAG_WS`.

---

## 4. Remaining Items / Pending Live Checks (Next DSU Build)

- [ ] **Rebuild full DSU image (`--debug-adb`, without `--trim-dsu`) & flash on `47768419` (32 GB userdata).**
- [ ] **Verify §3 fixes on fresh boot:**
  - SurfaceFlinger stays at `120–144 Hz` during Launcher/app open-close transitions (`touchTimer`, `ContentDetection=false`, `HiBoard` not locking `60 Hz`).
  - Automatic screen-off + kernel deep sleep (`stay_on_while_plugged_in=0`, no `DIAG_WS` suspend aborts, `AnyMotionDetector` wake lock <=10–15 s).
  - Launcher `8X5` grid + blurred drawer, English Calendar holidays/widgets, AiTranslate sidebar languages, SuperX Origin Notification labels, DT2W/DT2S, 3-finger screenshot, Camera → VivoGallery preview, PipaDolby M3 UI, and 10-step volume keys.
- [ ] **Two-person (sibling) rejection test on Megvii:** Confirm an un-enrolled person cannot unlock `Face1` (`minMatchScore=68`; tune `persist.sys.pipa.face_score` if needed).
- [ ] **Optional stage cleanup:** Temporary scratch/unpack folders under `work/originos6_stage` can be removed once testing is complete.
