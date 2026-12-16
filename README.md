<div align="center">

# Xiaomi Pad 6 (`pipa`) — Multi-ROM Porting Suite

**End-to-End Windows Porting Pipeline, HAL Bridges, Custom Mods & Technical Reference for `pipa` (`sm8250`)**

[![Device](https://img.shields.io/badge/Device-Xiaomi%20Pad%206%20(pipa)-1f6feb?style=for-the-badge)](docs/architecture/01-PORTING-ARCHITECTURE.md)
[![OriginOS](https://img.shields.io/badge/OriginOS%206-Android%2016%20(DPD2345)-0ea5e9?style=for-the-badge)](#2-project-1--vivo-originos-6-dpd2345--android-16)
[![HyperOS](https://img.shields.io/badge/HyperOS%203-Android%2016%20(sheng)-f97316?style=for-the-badge)](#3-project-2--xiaomi-hyperos-3-sheng_eea--android-16)
[![ZUI](https://img.shields.io/badge/ZUI%2017-Android%2015%20(TB320FC)-8b5cf6?style=for-the-badge)](#4-project-3--lenovo-zui-17-tb320fc_row--android-15)
[![ColorOS](https://img.shields.io/badge/ColorOS%2016%2F17-Archived%20Guide-64748b?style=for-the-badge)](docs/coloros-oplus/06-COLOROS-OPLUS16-17-PORT-GUIDE.md)
[![Kernel](https://img.shields.io/badge/Kernel-4.19.246%20%2B%20KernelSU--Next-10b981?style=for-the-badge)](#1-shared-treble--kernel-compatibility-architecture)

*Three complete Android 15/16 tablet ROM ports (plus archived ColorOS 16/17 engineering guide) built on `pipa`'s untouched API-30 (`FCM Level 5`) vendor and `4.19` kernel.*

[Portfolio](#rom-portfolio-overview) • [Structure](#repository-structure) • [Architecture](#1-shared-treble--kernel-compatibility-architecture) • [OriginOS 6](#2-project-1--vivo-originos-6-dpd2345--android-16) • [HyperOS 3](#3-project-2--xiaomi-hyperos-3-sheng_eea--android-16) • [ZUI 17](#4-project-3--lenovo-zui-17-tb320fc_row--android-15) • [Build & Flash](#5-shared-tooling-build--flashing-guide) • [Docs](#6-known-caveats--documentation-index)

</div>

---

> [!IMPORTANT]
> **Binary Releases & Git Repo Split:** Proprietary `hos3pad6` / `pipa` base images, donor ROM partitions/APKs, compiled `.apk`/`.jar`/`.so` binaries, TFLite/Megvii weights, and signing keystores are excluded via [`.gitignore`](.gitignore). GitHub hosts all builders, Java/Smali sources, overlays, and documentation; full flashable images and DSU packages (~`5–13 GB` per ROM, exceeding GitHub's `2 GB` release-asset cap and Telegram's `4 GB` Premium cap) must be hosted externally (e.g., PixelDrain `<= 20 GB`/file) or rebuilt locally from your own firmware dumps.

---

## Repository Structure

```text
├── scripts/
│   ├── common/      # check_toolchain.py, rom_unpack.py, rom_inventory.py, audit_port.py
│   ├── originos6/   # port_pipa_originos6.py, patch_originos6_jars.py
│   ├── hyperos3/    # port_pipa.py, build_hos3_dsu.py, build_pipa_custom_hos3.ps1, build_seccenter_overlay.ps1
│   └── zui17/       # port_pipa_zui17.py
├── docs/
│   ├── 00-PROJECT-HISTORY-AND-BASES.md
│   ├── architecture/   # 01-PORTING-ARCHITECTURE.md, 02-PARTITION-PATCH-RECIPE.md, 03-PORTING-PLAYBOOK.md
│   ├── originos6/      # 04-ORIGINOS6-LIVE-FIXES.md, 05-ORIGINOS6-PROGRESS-AND-NEXT.md
│   └── coloros-oplus/  # 06-COLOROS-OPLUS16-17-PORT-GUIDE.md (archived ColorOS 16/17 bring-up guide)
├── src/                # Custom APKs, framework hooks & hardware RRO overlays
└── work/originos6_stage/  # Tracked Java/C/Smali sources for PipaFaceHal, PipaDolby, PipaHalBridge
```

---

## ROM Portfolio Overview

| Port Project | Donor Source | Android / SDK | Main Builder(s) | EROFS Repack | Hardware RRO & Custom Modules |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Vivo OriginOS 6** | `DPD2345` (`DPD2345_A_16.2.12.1.W10`) | Android 16 / SDK 36 | `scripts/originos6/port_pipa_originos6.py`, `patch_originos6_jars.py` | Uncompressed (`-b 4096`) *(avoids `lz4` `-EIO`)* | `PipaOriginHardwareOverlay`, `PipaFaceHal` + `PipaFaceService` (Megvii), `PipaDolby`, `PipaHalBridge`, `MiuiCameraShim`, `PipaEn_*` |
| **Xiaomi HyperOS 3** | `sheng_eea` (`OS3.0.2.0.WNXEUXM` / `OS3.0.306`) | Android 16 / SDK 36 | `scripts/hyperos3/port_pipa.py`, `build_hos3_dsu.py` | Compressed (`-zlz4hc`) | 5 Xiaomi-signed `pipa` SDK-34 RROs, `PipaCustomisation`, `PipaSpoofHooks`, `PipaSettingsOverlay`, `PipaSecCenterOverlay`, `PipaFrameworkOverlay` |
| **Lenovo ZUI 17** | `TB320FC_ROW` (`ZUI_17.0.356_260601`) | Android 15 / SDK 35 | `scripts/zui17/port_pipa_zui17.py` | Compressed (`-zlz4hc`) | `PipaZuiHardwareOverlay`, `PipaCustomisation`, `MiuiCamera` + `public.libraries-miuicamera.txt` |
| **ColorOS 16 / 17** *(Archived)* | `OPD2514` (`OPD2514_16.0.10.501`) + OPlus 17 | Android 16 / 17 | Archived in [`docs/coloros-oplus/06-COLOROS-OPLUS16-17-PORT-GUIDE.md`](docs/coloros-oplus/06-COLOROS-OPLUS16-17-PORT-GUIDE.md) | Uncompressed (dropped) | `pipa_netbpfload`, `PipaOplusHardwareOverlay`, `OplusBootReg` bypass, full bring-up + animation analysis |

---

## 1. Shared Treble & Kernel Compatibility Architecture

Xiaomi Pad 6 (`pipa`, Qualcomm `sm8250` / `kona`, Model `23043RP34C`) shipped with an **Android 11 / API 30 (`target-level="5"`)** vendor freeze and a non-GKI **Linux 4.19** kernel. Every port in this workspace keeps `pipa`'s `vendor.img`, `odm.img`, `dtbo.img`, `vendor_boot.img`, and all 17 Qualcomm SoC firmware partitions (`xbl`, `abl`, `tz`, `hyp`, `modem`, `dsp`, etc.) 100% untouched, and bridges Android 15/16 upper partitions across four layers (detailed in [`docs/architecture/01-PORTING-ARCHITECTURE.md`](docs/architecture/01-PORTING-ARCHITECTURE.md)):

```mermaid
flowchart LR
    D["Donor Upper OS<br/>OriginOS 6 (A16) • HyperOS 3 (A16) • ZUI 17 (A15)"] --> B2["Legacy VNDK APEX<br/>com.android.vndk.v30..v34"]
    D --> B3["VINTF Level 5 Matrix<br/>compatibility_matrix.5.xml"]
    D --> B4["Dynamic SELinux CIL<br/>secilc + 30.0.cil"]
    B2 --> V["Untouched pipa Base<br/>vendor + odm (API 30 / FCM 5)"]
    B3 --> V
    B4 --> V
    K["4.19.246-N0-kernel+<br/>eBPF • BinderFS • EROFS • KSU-Next • OrangeFox"] --> D
    K --> V
```

- **Bridge A · Kernel (`boot.img`):** `4.19.246-N0-kernel+` (Clang `20.0.0`) with backported `CONFIG_BPF*` (`netbpfload`), `CONFIG_ANDROID_BINDERFS`, `CONFIG_EROFS_FS*`, `CONFIG_OVERLAY_FS*`, manual-hook KernelSU-Next, and embedded OrangeFox Recovery ramdisk.
- **Bridge B · VNDK Runtime:** Retains `/system_ext/apex/com.android.vndk.v30.apex` (mandatory for `pipa` API-30 HALs) alongside `v31`–`v33`/`v34`.
- **Bridge C · VINTF Matrix:** Keeps `system/etc/vintf/compatibility_matrix.5.xml` (`level="5"`), and marks donor-only HALs `optional="true"` where needed (`patch_vintf_device_matrix`).
- **Bridge D · SELinux & AVB:** `odm/etc/selinux/precompiled_sepolicy` `.sha256` intentionally mismatches Android 15/16 platform hashes so `init` runs `secilc` at boot against `30.0.cil`. `vbmeta.img` and `vbmeta_system.img` set AVB `flags = 3` (`00 00 00 03` at offset `0x78`).
- **Never Flash Donor `*_dlkm` or Bootloader Images:** `system_dlkm`, `vendor_dlkm`, `odm_dlkm`, and donor `xbl`/`abl`/`tz`/`modem` are excluded from all flash manifests because `pipa`'s `4.19` kernel is monolithic.

---

## 2. Project 1 — Vivo OriginOS 6 (`DPD2345` · Android 16)

**Builders:** [`scripts/originos6/port_pipa_originos6.py`](scripts/originos6/port_pipa_originos6.py), [`scripts/originos6/patch_originos6_jars.py`](scripts/originos6/patch_originos6_jars.py)  
**Docs:** [`docs/originos6/04-ORIGINOS6-LIVE-FIXES.md`](docs/originos6/04-ORIGINOS6-LIVE-FIXES.md) • [`docs/originos6/05-ORIGINOS6-PROGRESS-AND-NEXT.md`](docs/originos6/05-ORIGINOS6-PROGRESS-AND-NEXT.md)

### Status Summary
> **`✅ Verified`** = verified live on DSU boot (`47768419`) • **`📦 Staged`** = implemented in repo scripts/JARs/APKs, ready for next DSU rebuild

| Subsystem | Technical Fix | Status |
| :--- | :--- | :--- |
| **Init & SELinux Boot** | Bypassed `/system/bin/init` `vfcheck()` survival reboot (`@0x21927c`); stripped unsupported `init.vivo.*.rc` & `mount_cota`; registered `pipa_release.jks` (`seinfo=platform`); added `bluetooth_prop` & `hal_micharge_client` CIL rules; unpacked/repacked as uncompressed EROFS (`-b 4096`) to avoid `z_erofs_lz4_decompress -EIO` | ✅ Verified |
| **SystemUI & Navigation** | Bypassed `UmetripSdk` signature `SIGKILL`s in `SystemUI.apk`; pre-granted `BLUETOOTH_*` permissions; fixed `UpSlide.apk` (`BackGestureProcessor.D = 0`) + enabled Smart Sidebar (`ro.vivo.software.sidebar=1`); fixed `VivoFreeformTaskController` launch NPE | ✅ Verified |
| **2D RGB Face Unlock** | `PipaFaceHal` (`services.jar`) + `PipaFaceService` (`com.pipa.facehal`) using C Ashmem JNI (`pipa_shm_jni.c`, avoiding `libc++_shared.so`) + Megvii Face++ (`Live` check, `minMatchScore=68`, AES-256-GCM storage, `4→3→2→1→0` `180 ms` enroll progression) | ✅ Verified |
| **Audio Policy & Dolby** | Adapted `audio_policy_configuration.xml` + redirected `libaudiopolicycomponents.so` / `libaudiopolicyenginedefault.so`; bypassed `"AUDIO_STREAM_"` filter `@0x28228`; 10-step volume keys (`VivoAudioServiceExtension`); `PipaDolby.apk` M3 UI + Direct-Boot session-`0` `libhwdap.so` + QS overlays | ✅ Audio/Engine Live / 📦 M3 UI & Volume Staged |
| **Camera & Gallery** | Bypassed `IVivoCameraProvider` waits across 6 native offsets (`cameraserver`, `libcameraservice.so`, `libvivocameraservice.so`, `libvivo.pap.vivocameraprovider.client.so`); installed HyperOS 2 `MiuiCamera` (`5.1.001260.0`) + `MiuiCameraShim` + SDK 36 `StreamConfigurationMap` & `Gi()Z=0` HAL JPEG fixes; updated `VivoGallery.apk` | ✅ Camera Verified / 📦 Gallery Staged |
| **GMS, IME & Assistant** | Enabled CN GMS (`VivoPmsImpl`), removed `GooglePlayServicesUpdater` stub, installed `Phonesky` / `Velvet` / `Gboard`; mapped long-press Power → Google Assistant (`SingleKeyGestureDetector`, `VivoInputPolicy`) + `CONTEXTUAL_SEARCH`; debloated `VideoPlayer`, `WPSLauncher`, `Email` | ✅ Verified / 📦 P1 Staged |
| **Brightness & Tap Wake** | Linear ARGB `VivoLightImplImpl`, `algo2LcmFloatForId` bypass, `DisplayPowerController` minimum/sync fix, HBM off (`display_id_*.xml`); wired `ITouchFeature@1.0` (`0x100`) DT2W & DT2S (`PipaHalBridge`, `TouchScreenService`, `PowerManagerService`) | 📦 Staged |
| **3-Finger Shot, USB, Battery & OTA** | Prevented `ThreeFingerGesture` / `WindowManagerService` `libinputflinger.so` `SIGABRT`; defaulted unlocked USB to `"mtp"`; fixed false Vivo `LastMode` 30s shutdown & wired `updateChargeLimit`; disabled OTA/COTA props | 📦 Staged |
| **Tablet UI & Localization** | Added `BBKLauncher2` `8X5` grid (`layoutType=9`) + drawer blur fix; translated `VivoCalendar` holidays/DB/widgets + RROs; updated `SystemUIPlugin`, `VivoAssistant`, `AiTranslate{,Base}` | 📦 Staged |
| **144 Hz Fluidity & Sleep** | Prioritized `/product/etc/build.prop` + `pipa_display_props.rc` SF flags (`touch_timer=4000`, `idle_timer=4000`, `ContentDetection=false`), blocked `<120 Hz` XML/orientation drops (`WindowRequestManager`, `PhysicalDisplay`); seeded `stay_on_while_plugged_in=0`, capped `AnyMotionDetector` (`10s`/`15s`), disabled `diag_mdlog` & sensor diag buffer log | 📦 Staged |

<details>
<summary><b>OriginOS 6 Custom Source Modules & Binary Hooks (Expand)</b></summary>

- **Framework Bridge (`PipaHalBridge.smali` & `PipaDolbyBridge.smali`):** `work/originos6_stage/_smali/services/smali/com/pipa/hal/` — one-time `pipa_tap_defaults_v1` / `pipa_p1_defaults_v1` / `pipa_p2_defaults_v1` initialization, `ITouchFeature` DT2W toggle, `IMiCharge.setInputSuspendState` charge limiter.
- **2D Face Unlock Bridge:** `work/originos6_stage/_pipaface_build/{hal_src,apk_src,native,hal_stubs}` built by `build_pipaface_hal.py` & `build_pipaface_apk.py`.
- **Dolby Atmos Controller & QS Overlays:** `work/originos6_stage/_pipadolby_build/{apk_src,build_pipadolby_apk.py}`.
- **Camera Shims & Hardware RRO:** `src/MiuiCameraShim/` (8 `miui.*` classes inlined into `MiuiCamera.apk`), `src/PipaOriginHardwareOverlay/` (144 Hz defaults, linear brightness bounds `8..4095`, non-telephony tablet flags).

</details>

---

## 3. Project 2 — Xiaomi HyperOS 3 (`sheng_eea` · Android 16)

**Builders:** [`scripts/hyperos3/port_pipa.py`](scripts/hyperos3/port_pipa.py), [`scripts/hyperos3/build_hos3_dsu.py`](scripts/hyperos3/build_hos3_dsu.py), [`scripts/hyperos3/build_pipa_custom_hos3.ps1`](scripts/hyperos3/build_pipa_custom_hos3.ps1), [`scripts/hyperos3/build_seccenter_overlay.ps1`](scripts/hyperos3/build_seccenter_overlay.ps1)  
**Docs:** [`docs/architecture/01-PORTING-ARCHITECTURE.md`](docs/architecture/01-PORTING-ARCHITECTURE.md) • [`docs/architecture/02-PARTITION-PATCH-RECIPE.md`](docs/architecture/02-PARTITION-PATCH-RECIPE.md) • [`docs/architecture/03-PORTING-PLAYBOOK.md`](docs/architecture/03-PORTING-PLAYBOOK.md)

Ports **Xiaomi Pad 6S Pro 12.4 (`sheng_eea`)** HyperOS 3 (`OS3.0.2.0.WNXEUXM` / `OS3.0.306`, Android 16 / SDK 36) onto `pipa`:

### Core Partition Adaptation (`port_pipa.py`)
- **Zero Framework Signature Patch Needed for Official Overlays:** Transplants all 5 Xiaomi-signed `pipa` SDK-34 hardware RROs (`AospFrameworkResOverlay`, `DevicesAndroidOverlay`, `DevicesOverlay`, `MiTelephonyExtResOverlay`, `MiuiFrameworkResOverlay`) alongside `pipa.xml`, dual-panel `display_id_*.xml`, and `pipa` `MiuiCamera.apk` (`compileSdkVersion=34`).
- **Kernel & AVB Integration:** Supports `--custom-kernel` injection into `boot.img` via `magiskboot.exe` (`replace_boot_kernel`) while preserving OrangeFox recovery, plus `vbmeta*` `flags=3`.
- **HyperOS 3 Feature Props:** Configures `ro.product.property_source_order=odm,vendor,product,system_ext,system`, `ro.product.build.16k_page.enabled=false`, `4096` page size, `persist.sys.smartpower.*=144`, `persist.vendor.dfps.level=144`, `background_blur`, `support_ultra_hdr`, and `sothx_project_treble_*` workstation/magic-window/freeform desktop unlocks.
- **Selective App Removal & Injection:** Interactive `--remove-apps` debloat and `--add-apks` / `--add-priv-apks` injection with automatic `fs_config` / `file_contexts` reconciliation (`-zlz4hc` EROFS).

### Custom HyperOS 3 Enhancements (`build_hos3_dsu.py` & `src/`)
- **`PipaCustomisation` (`src/PipaCustomisation/`, built by `build_pipa_custom_hos3.ps1`) + `PipaSettingsOverlay`:** Native Android Settings integration (`other_personal_settings.xml` top category) exposing:
  - **Google Photos Unlimited Spoof** (`pipa_spoof_photos`)
  - **Per-App SoC Spoof** (`QTI SM8750-AB` / `sun`, `pipa_spoof_soc`)
  - **Per-App Device Identity Spoof** (`Xiaomi Pad 7 Ultra / yudi`, `Xiaomi 15 Ultra / xuanyuan`, `ASUS ROG Phone 9`, `RedMagic 10 Pro`, `pipa_spoof_device`)
  - **System & Power Controls:** `FLAG_SECURE` screenshot bypass (`pipa_disable_secure`), Refresh Rate switcher (`Auto Smart VRR / 60 / 90 / 120 / 144`), Thermal scenarios (`Stock Auto 10`, `Balanced & Cool 0`, `MGAME 19`, `Max Boost 25`), and Bypass Charging (`pipa_bypass_charging`).
- **`PipaSpoofHooks.java` (`src/PipaSpoofHooks/`):** Framework hook injecting `NEXUS_PRELOAD`, `PIXEL_EXPERIENCE`, `GOOGLE_BUILD`, and `GOOGLE_EXPERIENCE` for Google Photos while mutating `android.os.Build` fields per app (exempting protected system packages).
- **`pipa.xml` & Product Property Unlocks (`build_hos3_dsu.py`):** Fixes stray trailing `<bool>` tags after `</features>`, unlocks `support_dolby`, `support_bt_dolby`, `support_displayfeature_gamemode_HDR`, `support_wild_boost_bat_perf`, `support_video_dfps`, AI subtitles, and cleans `ZuiTaskbar` leftovers.
- **Supporting Overlays & Apps:** `PipaSecCenterOverlay` (hides non-functional GameBird pill in `MIUISecurityCenterGlobalPad`), `PipaFrameworkOverlay` (disables unsupported AOD), `MIUIThemeManagerGlobal` (`priv-app` + `privapp-permissions-thememanager.xml`), and `KernelSU_Next_v3.4.2`.

---

## 4. Project 3 — Lenovo ZUI 17 (`TB320FC_ROW` · Android 15)

**Builder:** [`scripts/zui17/port_pipa_zui17.py`](scripts/zui17/port_pipa_zui17.py)  
**Hardware Overlay:** [`src/PipaZuiHardwareOverlay/`](src/PipaZuiHardwareOverlay/)

Ports **Lenovo Tab (`TB320FC_ROW`) ZUI `17.0.356_260601` (Android 15 / SDK 35)** onto `pipa`:

- **Display, Refresh Rate & Panel RRO (`PipaZuiHardwareOverlay`):** Transplants `pipa` `display_id_*.xml`; applies `PipaZuiHardwareOverlay.apk` (`config_defaultRefreshRate=144`, `config_defaultPeakRefreshRate=144`, `config_automatic_brightness_available=true`, `config_powerDecoupleAutoSuspendModeFromDisplay=true`, brightness bounds `8..4095`, non-telephony tablet flags); sets ZUI LGSI props (`ro.config.lgsi.default_refreshrate=144`, `available_refreshrates=30_60_90_120_144`, `dfps=144`).
- **VNDK & Partition Adaptation:** Removes donor `com.android.vndk.v34.apex` (retains ZUI's `v30..v33`), builds a clean `mi_ext.img` stub so `pipa`'s `fstab.qcom` mounts cleanly, and repacks `system`/`system_ext`/`product` with `mkfs.erofs -zlz4hc`.
- **Camera, Customisation & Debloat:** Bundles `PipaCustomisation.apk`, `KernelSU.apk`, `MiuiCamera.apk` + `system_ext/lib64/*.so` (`public.libraries-miuicamera.txt`), patched `framework.jar` & `services.jar`, and strips unwanted prebuilt Google media apps (`Chrome`, `Drive`, `Gmail2`, `Maps`, `Meet`, `Photos`, `Videos`, `YouTube`, `YTMusic`).
- **Early ADB Diagnostics (`--debug-adb`):** Optionally injects `pipa_debug_adb.rc` (`persist.sys.zui.dis_adb_auth=true`, `persist.vendor.lgsi.adbdebug=true`) and host `adbkey.pub`.

---

## 5. Shared Tooling, Build & Flashing Guide

### Host Requirements (Windows)
- **Python `3.10+`** (tested on `3.14`), **JDK 17+** (`javac`, `keytool`), and **Android SDK Build-Tools `36.1.0`** (`aapt2.exe`, `d8.bat`, `zipalign.exe`, `apksigner.bat`, `android-36/android.jar`).
- Local utilities under `tools/`: `tools/erofs/{extract,mkfs,fsck}.erofs.exe`, `tools/jars/apktool.jar`, `tools/bin/{payload-dumper-go,magiskboot,7za,adb,fastboot}.exe`.

### Shared CLI Tools (`scripts/common/`)
- **Verify toolchain:** `python scripts/common/check_toolchain.py`
- **Unpack any donor ROM** (OTA `.zip`, `payload.bin`, `.new.dat.br`, `super.img`, sparse `.img`): `python scripts/common/rom_unpack.py --input "<rom>" --out "work/donor_images"`
- **Inventory removable donor apps:** `python scripts/common/rom_inventory.py --images "work/donor_images"`
- **Pre-flash static port audit** (VINTF, AVB `flags=3`, SELinux contexts, overlays, `build.prop`): `python scripts/common/audit_port.py --port-dir "work/output_port_originos6"` *(or `work/output_port`)*

### Building Clean Release Ports

> Omit `--debug-adb` when packaging public releases so `ro.adb.secure=1` remains enforced and `/product/etc/init/pipa_debug_adb.rc` is excluded.

```powershell
# 1. OriginOS 6: rebuild framework JARs, then pack DSU (32 GB userdata recommended, no --trim-dsu) + fastbootd output
python scripts/originos6/patch_originos6_jars.py
python scripts/originos6/port_pipa_originos6.py --dsu-zip "work/dsu_port_originos6.zip"

# 2. HyperOS 3: pack base port, then build customized DSU (PipaCustomisation, PipaSecCenterOverlay, KSU-Next)
python scripts/hyperos3/port_pipa.py --base "hos3pad6/images" --donor "work/donor_images" --out "work/output_port"
python scripts/hyperos3/build_hos3_dsu.py

# 3. Lenovo ZUI 17: pack DSU + fastbootd output
python scripts/zui17/port_pipa_zui17.py --dsu-zip "work/dsu_port_zui17.zip"
```

### Flashing Options
- **DSU (Dynamic System Update):** Copy the generated Zip64 `*_dsu*.zip` (`system.img`, `system_ext.img`, `product.img`) to device storage and sideload via Android DSU with **32 GB** userdata allocation.
- **Full `fastboot` + `fastbootd` (`flash_windows.ps1`):** Flashes `pipa`'s 22 base bootloader/boot/DTBO images + `vbmeta`/`vbmeta_system` (`--disable-verity --disable-verification`), reboots to `fastbootd`, and recreates + flashes `_a` dynamic partitions (`vendor`, `odm`, `system`, `system_ext`, `product`, `mi_ext`).

---

## 6. Known Caveats & Documentation Index

- **Camera HAL debug warning:** Never run `adb shell dumpsys media.camera` during active camera tests (`ICameraProvider::debug` restarts `pipa`'s `provider@2.4` daemon).
- **2D Face Unlock security model:** `PipaFaceHal` runs CPU/RGB Megvii Face++ liveness on Android `CONVENIENCE` tier (`SensorStrength = 0`, `oemStrength = 4095`). Tune `persist.sys.pipa.face_score` (`68` default) if stricter rejection is needed.
- **PowerShell / ADB safety:** Use `;` instead of `&&` on Windows PowerShell `5.1`, and never run unquoted recursive `grep` over device `/` (opening raw `/dev/sp_kernel` / `/dev/spss_utils` / `/dev/subsys_slpi` character nodes can crash Qualcomm subsystems).

| Document | Contents |
| :--- | :--- |
| [`docs/00-PROJECT-HISTORY-AND-BASES.md`](docs/00-PROJECT-HISTORY-AND-BASES.md) | Master summary of all 4 ROM families, `hos3pad6` / `4.19.246` / `5.10.404R` bases, OneUI `boot_2.img` comparison & release rules |
| [`docs/architecture/01-PORTING-ARCHITECTURE.md`](docs/architecture/01-PORTING-ARCHITECTURE.md) | Base vs donor layering & the 4 Treble/kernel compatibility bridges |
| [`docs/architecture/02-PARTITION-PATCH-RECIPE.md`](docs/architecture/02-PARTITION-PATCH-RECIPE.md) | Partition disposition table, RRO swaps, `pipa.xml`, `display_id_*.xml`, & EROFS rules |
| [`docs/architecture/03-PORTING-PLAYBOOK.md`](docs/architecture/03-PORTING-PLAYBOOK.md) | Toolchain inventory, 3-step porting workflow, & bootloop troubleshooting matrix |
| [`docs/originos6/04-ORIGINOS6-LIVE-FIXES.md`](docs/originos6/04-ORIGINOS6-LIVE-FIXES.md) | Initial Dec 9 OriginOS 6 live bring-up analysis |
| [`docs/originos6/05-ORIGINOS6-PROGRESS-AND-NEXT.md`](docs/originos6/05-ORIGINOS6-PROGRESS-AND-NEXT.md) | Active Dec 12 OriginOS 6 tracker (live telemetry, staged P1/P2/144Hz/sleep fixes, TODOs) |
| [`docs/coloros-oplus/06-COLOROS-OPLUS16-17-PORT-GUIDE.md`](docs/coloros-oplus/06-COLOROS-OPLUS16-17-PORT-GUIDE.md) | Complete ColorOS 16 (`OPD2514`) & OPlus 17 engineering guide & animation analysis |
| [`.agents/skills/pipa-rom-porter/SKILL.md`](.agents/skills/pipa-rom-porter/SKILL.md) | Interactive ROM porting & customization SOP for this workspace |
