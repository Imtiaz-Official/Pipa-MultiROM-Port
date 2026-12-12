# Pipa_OriginOs6Port

**Vivo OriginOS 6 (`DPD2345` / Android 16 / SDK 36) Port & Tooling for Xiaomi Pad 6 (`pipa` / `sm8250`)**

This repository contains the Windows/Python ROM porting pipeline, framework Smali patchers, native/HAL shims, custom Java/C service modules, RRO overlays, and reverse-engineering documentation for running **Vivo OriginOS 6 (`DPD2345_A_16.2.12.1.W10`)** on the **Xiaomi Pad 6 (`pipa`, Snapdragon 870 / `kona`)**.

> **Important:** Proprietary firmware images, vendor blobs, compiled APKs/JARs, TFLite/Megvii binary weights, and signing keystores are intentionally excluded via [`.gitignore`](.gitignore). Supply your own base (`hos3pad6` / `pipa`) and donor (`DPD2345`) images locally to build.

---

## Architecture Overview

`pipa` originally shipped with an **Android 11 / API 30 (`target-level="5"`)** Treble vendor and a non-GKI **Linux 4.19** kernel. Booting Android 16 (`SDK 36`) OriginOS 6 relies on four cross-version compatibility bridges (detailed in [`docs/01-PORTING-ARCHITECTURE.md`](docs/01-PORTING-ARCHITECTURE.md)):

| Layer / Bridge | Target | Role |
| :--- | :--- | :--- |
| **Upper OS (Donor)** | Vivo Pad3 (`DPD2345_A_16.2.12.1.W10`, Android 16 / SDK 36) | `system`, `system_ext`, `product` (EROFS `lz4hc`) + patched framework JARs & localized APKs |
| **Hardware Vendor (Base)** | Xiaomi Pad 6 (`pipa`, FCM Level 5) | Untouched `vendor` & `odm` HALs, Adreno 650 GPU drivers, audio DAX/mixer XMLs, 144 Hz panel config |
| **Bridge A — Kernel** | Custom `4.19.246-N0-kernel+` + OrangeFox ramdisk | Backported eBPF (`netbpfload`), BinderFS, EROFS LZ4, OverlayFS, and built-in KernelSU-Next hooks |
| **Bridge B — VNDK** | `/system_ext/apex/com.android.vndk.v30.apex` | Provides the API-30 VNDK runtime required by `pipa`'s untouched `vendor` HALs |
| **Bridge C — VINTF** | `compatibility_matrix.5.xml` + `patch_vintf_device_matrix` | Marks donor-only Vivo/QTI HALs `optional="true"` while keeping `pipa` FCM level 5 HALs valid |
| **Bridge D — SELinux** | Dynamic boot-time `secilc` CIL (`30.0.cil`) | Skips stale `odm/etc/selinux/precompiled_sepolicy` on hash mismatch and compiles against `30.0.cil` |

---

## Key Features & Fixes Implemented

### Core System, Connectivity & Audio
- **SystemUI & Edge Gestures:** Bypassed `UmetripSdk` (`libumejni.so`) signature-check kills in `SystemUI.apk`; fixed `UpSlide.apk` (`BackGestureProcessor.D = 0`) and enabled Smart Sidebar (`ro.vivo.software.sidebar=1`); fixed `VivoFreeformTaskController` NPE on launch.
- **Media Volume Control & Curves (`patch_audio_policy_config`):** Adapted `pipa`'s `/vendor/etc/audio/audio_policy_configuration.xml` under `/system/etc/audio_policy_configuration/`, redirected `libaudiopolicycomponents.so` & `libaudiopolicyenginedefault.so`, bypassed Vivo's `"AUDIO_STREAM_"` volumeGroup filter `@0x28228` in `lib64/libaudiopolicyenginedefault.so`, and configured 10-step volume button increments (`VivoAudioServiceExtension`).
- **Persistent Dolby Atmos (`PipaDolby`):** Standalone `com.pipa.dolby` (`PipaDolby.apk`) Material 3 controller + Direct-Boot persistence + Quick Settings tile (`DolbyTileService` + `SystemUI`/`SystemUIPlugin` RROs) driving `libhwdap.so` on session `0`.
- **Google Services & Debloat:** Enabled CN GMS (`VivoPmsImpl.disableCnGmsAppsIfNeed()` + `persist.vivo.disable.cngms=no`), removed `GooglePlayServicesUpdater` stub shadowing Play Store, installed `Phonesky` / `Velvet` / `Gboard` (replacing `JoviIme`/`Baidu`), enabled `CONTEXTUAL_SEARCH` + long-press Power → Google Assistant, and debloated `VideoPlayer`, `WPSLauncher`, and `Email`.

### Hardware Bridges, Camera & Sensors
- **Software 2D RGB Face Unlock (`PipaFaceHal` + `PipaFaceService`):** End-to-end AIDL `IFace` / `ISession` + Vivo `ISessionExt` bridge inside `services.jar` (`PipaFaceHal.java`) communicating with `com.pipa.facehal.FaceHalService` using Ashmem IPC (`pipa_shm_jni.c`) and Megvii Face++ liveness & encrypted template storage (`MegviiEncryptor.java`).
- **Camera (`MiuiCamera` + `VivoGallery`):** Replaced blocked `VivoCamera` with HyperOS 2 non-Leica `MiuiCamera` (`5.1.001260.0`) + `MiuiCameraShim` classes, patched `StreamConfigurationMap` SDK 36 signature and direct HAL capture (`Gi()=0`), bypassed `IVivoCameraProvider` binder hangs across `cameraserver` / `libcameraservice.so` / `libvivocameraservice.so` (`patch_cameraserver_binder_hang`), and fixed in-camera preview launch to `VivoGallery`.
- **Brightness & Display Range:** Linear ARGB `VivoLightImplImpl.setHardwareBrightness`, bypassed donor `algo2LcmFloatForId` curve compression in `LocalDisplayAdapter$BacklightAdapter`, fixed `DisplayPowerController` `stateMin` & `saveBrightnessInfo` sync, and disabled HBM cap in `display_id_*.xml` (`highBrightnessMode enabled="false"`).
- **Double Tap to Wake & Sleep:** Wired `PipaHalBridge.initDefaultTapGestures`, `ITouchFeature` (`TouchFeature@1.0`) DT2W bridge (`0x100`) in `TouchScreenService`, and `PowerManagerService`.
- **3-Finger Screenshot Crash Fix:** Guarded `ThreeFingerGesture` SmartShot/pilfer calls and blocked `WindowManagerService.requestTouchFromGestureOrMonitor` from crashing `libinputflinger.so`.
- **Battery, USB & OTA:** Fixed false Vivo `LastMode` 30s shutdown on Xiaomi `HealthInfo` bitmasks + wired `updateChargeLimit` (`BatteryService.smali`), defaulted unlocked USB to `"mtp"` (`UsbDeviceManager$UsbHandler.smali` + `init.usb.configfs.rc`), and disabled Vivo OTA/COTA props.

### UI Polish, 144 Hz Fluidity & Auto/Deep Sleep
- **Localization & Tablet Launcher:** Added `8X5` desktop grid option (`layoutType=9`) + drawer blur fix in `BBKLauncher2.apk`; translated holidays, DB & widgets in `VivoCalendar.apk` + RROs; localized/updated `SystemUIPlugin.apk`, `VivoAssistant.apk`, and `AiTranslateBase.apk`/`AiTranslate.apk`.
- **144 Hz Fluidity:** Prioritized `/product/etc/build.prop` + `pipa_display_props.rc` display flags (`ro.vendor.display.default_fps=144`, `ro.vendor.fps.switch.default=false`, `use_content_detection_for_refresh_rate=false`, `set_touch_timer_ms=4000`, `debug.sf.set_idle_timer_ms=4000`, `enable_frame_rate_override=false`, `debug.sf.latch_unsignaled=1`); blocked `<120` Hz XML throttling across `reqFps`/`touchMinFps`/`touchMaxFps` in `WindowRequestManager$WindowRequest`; disabled `needAdjusterFpsByWindowOrientation` 60 Hz landscape drop; defaulted `vivo_screen_refresh_rate_mode` fallback to `144`.
- **Auto Screen-Off & Deep Sleep:** Seeded `stay_on_while_plugged_in=0` once via `PipaHalBridge` (`pipa_p2_defaults_v1`), capped `AnyMotionDetector` Doze motion wake-lock/stale timeouts (`10s` / `15s`), disabled `diag_mdlog`/`diag_dci_sample_vendor` triggers in `/init.vivo.rc`, and set `debug.sensors.diag_buffer_log=false` to prevent `DIAG_WS` suspend aborts.

---

## Repository Structure

```text
.
├── docs/
│   ├── 01-PORTING-ARCHITECTURE.md      # Base vs donor layering & 4 Treble/kernel bridges
│   ├── 02-PARTITION-PATCH-RECIPE.md      # Partition swaps, overlays, displayconfig & EROFS rules
│   ├── 03-PORTING-PLAYBOOK.md            # Build commands & troubleshooting guide
│   ├── 04-ORIGINOS6-LIVE-FIXES.md        # Initial Dec 9 live findings (legacy snapshot)
│   └── 05-ORIGINOS6-PROGRESS-AND-NEXT.md # Current Dec 12 changelog, verified metrics & TODOs
├── scripts/
│   ├── port_pipa_originos6.py            # Main OriginOS 6 ROM & DSU packer
│   ├── patch_originos6_jars.py           # services.jar & vivo-services.jar Smali patcher
│   ├── audit_port.py                     # Pre-flash partition/VINTF/overlay/SELinux auditor
│   ├── rom_unpack.py                     # Multi-format ROM unpacker (payload/super/br/sparse)
│   ├── rom_inventory.py                  # Removable donor app & bloat inventory tool
│   ├── check_toolchain.py                # Windows build toolchain verifier
│   └── ...                               # HyperOS 3 / ZUI 17 reference scripts
├── src/
│   ├── MiuiCameraShim/                   # Inlined miui.* shims for MiuiCamera on OriginOS
│   ├── PipaOriginHardwareOverlay/        # Pipa hardware RRO resources for OriginOS 6
│   └── ...                               # Additional pipa overlays & spoof hooks
└── work/originos6_stage/
    ├── _pipaface_build/                  # PipaFaceHal, PipaFaceService (Megvii) & C Ashmem JNI
    ├── _pipadolby_build/                 # PipaDolby M3 UI, session-0 engine & QS overlays
    └── _smali/.../PipaHalBridge.smali    # Core Java-to-Xiaomi HAL/defaults bridge
```

---

## Quick Build Usage (Windows)

1. **Verify host tools** (`erofs`, `apktool`, `zipalign`, `apksigner`, `python`):
   ```powershell
   python scripts/check_toolchain.py
   ```
2. **Patch & rebuild `services.jar` and `vivo-services.jar`** (requires decompiled donor `_smali` under `work/originos6_stage/_smali`):
   ```powershell
   python scripts/patch_originos6_jars.py
   ```
3. **Pack OriginOS 6 DSU / fastbootd output** (do **not** use `--trim-dsu` if full features/apps are desired):
   ```powershell
   python scripts/port_pipa_originos6.py --dsu-zip "work/dsu_port_originos6.zip" --debug-adb
   ```
4. **Audit output before flashing**:
   ```powershell
   python scripts/audit_port.py --port-dir "work/output_port_originos6"
   ```

---

## Current Status

See [`docs/05-ORIGINOS6-PROGRESS-AND-NEXT.md`](docs/05-ORIGINOS6-PROGRESS-AND-NEXT.md) for verified DSU boot metrics (`§1`–`§2`), staged Dec 11–12 changes ready for the next full DSU rebuild (`§3`), and pending live tests (`§4`).
