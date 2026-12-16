<div align="center">

# Xiaomi Pad 6 (`pipa`) — Multi-ROM Porting Suite

**Automated Windows Porting Pipeline, Cross-Version HAL Bridges, Framework Hooks & Engineering Docs for `pipa` (`sm8250`)**

[![Device](https://img.shields.io/badge/Device-Xiaomi%20Pad%206%20(pipa)-1f6feb?style=for-the-badge)](docs/architecture/01-PORTING-ARCHITECTURE.md)
[![SoC](https://img.shields.io/badge/SoC-Snapdragon%20870%20(sm8250)-334155?style=for-the-badge)](#target-hardware--base-freeze)
[![OriginOS](https://img.shields.io/badge/OriginOS%206-Android%2016%20(DPD2345)-0ea5e9?style=for-the-badge)](#project-1--vivo-originos-6-dpd2345)
[![HyperOS](https://img.shields.io/badge/HyperOS%203-Android%2016%20(sheng)-f97316?style=for-the-badge)](#project-2--xiaomi-hyperos-3-sheng_eea)
[![ZUI](https://img.shields.io/badge/ZUI%2017-Android%2015%20(TB320FC)-8b5cf6?style=for-the-badge)](#project-3--lenovo-zui-17-tb320fc_row)
[![ColorOS](https://img.shields.io/badge/ColorOS%2016%2F17-Archived%20Guide-64748b?style=for-the-badge)](#archived-research--coloros-16--oplus-17)
[![Kernel](https://img.shields.io/badge/Kernel-4.19.246%20%2B%20KSU--Next-10b981?style=for-the-badge)](#treble--kernel-compatibility-architecture)

*Three complete Android 15/16 tablet ROM ports (plus archived ColorOS 16/17 engineering documentation) running on `pipa`'s untouched API-30 (`FCM Level 5`) vendor freeze and `4.19` kernel.*

[Portfolio](#rom-portfolio) • [Downloads](#downloads--release-hosting) • [Architecture](#treble--kernel-compatibility-architecture) • [Quick Start](#quick-start-build--flash) • [OriginOS 6](#project-1--vivo-originos-6-dpd2345) • [HyperOS 3](#project-2--xiaomi-hyperos-3-sheng_eea) • [ZUI 17](#project-3--lenovo-zui-17-tb320fc_row) • [Docs](#caveats--documentation-index)

</div>

---

> [!IMPORTANT]
> **Source & Tooling Repository Only (No Proprietary Firmware Blobs):** Base dumps (`hos3pad6/`), donor ROM partitions/APKs, compiled `.apk`/`.jar`/`.so` binaries, TFLite/Megvii weights, and signing keystores are excluded via [`.gitignore`](.gitignore). GitHub hosts all builders, Java/C/Smali sources, overlays, and engineering docs; full builds (`~5–13 GB` per ROM, exceeding GitHub's `2 GB` release cap and Telegram's `4 GB` Premium cap) are meant for external hosting (e.g., PixelDrain `<= 20 GB`/file) or local builds from your own firmware dumps.

---

## Target Hardware & Base Freeze

| Component | Exact Target / Baseline | Notes |
| :--- | :--- | :--- |
| **Device** | **Xiaomi Pad 6 (`pipa`)** · Model `23043RP34C` | Qualcomm `sm8250` (`kona` / SD 870) · Adreno 650 · `8 GB` RAM |
| **Display Panel** | `1800 × 2880` IPS LCD · Up to `144 Hz` | Dual-panel `display_id_*.xml` configs (`HBM` unlocked to `1.0`) |
| **Vendor / ODM** | `pipa` CN `OS2.0.14.0.UMZCNXM` (**untouched**) | **Android 11 / API 30 (`target-level="5"` FCM freeze)** |
| **Kernel & Recovery** | `4.19.246-N0-kernel+` (`Clang 20.0.0`, `git 13290119`) | Boot v3 + backported `eBPF`, `BinderFS`, `EROFS`, `KSU-Next` + `OrangeFox` |
| **Firmware & AVB** | `17` untouched `sm8250` partitions + `vbmeta*` (`flags=3`) | `system_dlkm` / `vendor_dlkm` / `odm_dlkm` strictly omitted |

---

## ROM Portfolio

| ROM Family | Donor Base | Android / SDK | Builder(s) | EROFS Mode | Build Audit |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Vivo OriginOS 6** | `DPD2345` (`DPD2345_A_16.2.12.1.W10`) | Android 16 / SDK 36 | [`port_pipa_originos6.py`](scripts/originos6/port_pipa_originos6.py)<br/>[`patch_originos6_jars.py`](scripts/originos6/patch_originos6_jars.py) | Uncompressed (`-b 4096`) *(5.10 DSU safe)* | **25/25 PASS** *(Clean Dec 16)* |
| **Xiaomi HyperOS 3** | `sheng_eea` (`OS3.0.2.0.WNXEUXM` / `OS3.0.306`) | Android 16 / SDK 36 | [`port_pipa.py`](scripts/hyperos3/port_pipa.py)<br/>[`build_hos3_dsu.py`](scripts/hyperos3/build_hos3_dsu.py) | Compressed (`-zlz4hc`) | **27/27 PASS** |
| **Lenovo ZUI 17** | `TB320FC_ROW` (`ZUI_17.0.356_260601`) | Android 15 / SDK 35 | [`port_pipa_zui17.py`](scripts/zui17/port_pipa_zui17.py) | Compressed (`-zlz4hc`) | **26/26 PASS** *(Clean Dec 16)* |
| **ColorOS 16 / 17** | `OPD2514` (`16.0.10.501`) + OPlus 17 | Android 16 / 17 | *Archived Engineering Guide* | Uncompressed *(Dropped)* | [See Full Guide](docs/coloros-oplus/06-COLOROS-OPLUS16-17-PORT-GUIDE.md) |

---

## Downloads & Release Hosting

All three release targets are built **without `--debug-adb`** (`ro.adb.secure=1`, `/product/etc/init/pipa_debug_adb.rc` confirmed absent via `dump.erofs --cat`) and split into **Fastboot/Fastbootd** (`28` images + `flash_windows.ps1`) and **DSU ZIP** (`system.img`, `system_ext.img`, `product.img`).

| ROM | Flash Format | Key Modules Highlight | Hosting Status |
| :--- | :--- | :--- | :--- |
| **OriginOS 6** (`DPD2345`) | Fastboot + DSU (`32 GB` userdata) | `PipaFaceHal`/`PipaFaceService` (Megvii 2D Face Unlock), `PipaDolby`, `MiuiCamera` `5.1`, Gboard, GMS, `111` English RROs | Clean builds verified locally *(External link pending)* |
| **HyperOS 3** (`OS3.0.306`) | Fastboot + DSU | `PipaCustomisation`, `PipaSpoofHooks`, `PipaSettingsOverlay`, `PipaSecCenterOverlay`, `5` official `pipa` RROs, PC Mode | Clean builds verified locally *(External link pending)* |
| **Lenovo ZUI 17** (`17.0.356`) | Fastboot + DSU | `PipaZuiHardwareOverlay`, `PipaCustomisation`, `MiuiCamera` + JNI libs, ZUI Taskbar/PC Mode, debloated GMS | Clean builds verified locally *(External link pending)* |

---

## Treble & Kernel Compatibility Architecture

Every port keeps `pipa`'s `vendor`, `odm`, `dtbo`, `vendor_boot`, and all 17 SoC firmware partitions untouched, bridging Android 15/16 upper partitions across four compatibility layers (details in [`docs/architecture/01-PORTING-ARCHITECTURE.md`](docs/architecture/01-PORTING-ARCHITECTURE.md)):

```mermaid
flowchart LR
    classDef upper fill:#0ea5e9,color:#fff,stroke:#0284c7,stroke-width:1px
    classDef bridge fill:#1e293b,color:#e2e8f0,stroke:#475569,stroke-width:1px
    classDef base fill:#10b981,color:#fff,stroke:#059669,stroke-width:1px

    D["Donor Upper OS<br/>OriginOS 6 (A16) • HyperOS 3 (A16) • ZUI 17 (A15)"]:::upper
    B2["Bridge B · VNDK APEX<br/>com.android.vndk.v30..v34"]:::bridge
    B3["Bridge C · VINTF Matrix<br/>compatibility_matrix.5.xml (FCM 5)"]:::bridge
    B4["Bridge D · SELinux + AVB<br/>secilc runtime + 30.0.cil + vbmeta flags=3"]:::bridge
    V["Untouched pipa Base<br/>vendor.img + odm.img (API 30 Freeze)"]:::base
    K["Bridge A · 4.19.246-N0-kernel+<br/>eBPF • BinderFS • EROFS • KSU-Next • OrangeFox"]:::bridge

    D --> B2 & B3 & B4
    B2 & B3 & B4 --> V
    K --> D & V
```

- **Bridge A · Kernel (`boot.img`):** `4.19.246-N0-kernel+` with backported `CONFIG_BPF*`, `CONFIG_ANDROID_BINDERFS`, `CONFIG_EROFS_FS*`, `CONFIG_OVERLAY_FS*`, manual-hook KernelSU-Next, and embedded OrangeFox recovery ramdisk.
- **Bridge B · Legacy VNDK:** Preserves `/system_ext/apex/com.android.vndk.v30.apex` for `pipa`'s API-30 vendor HALs alongside `v31`–`v33`/`v34`.
- **Bridge C · VINTF Level 5:** Retains `compatibility_matrix.5.xml` and relaxes donor-only HAL requirements (`optional="true"`).
- **Bridge D · Runtime SELinux & AVB:** Intentionally invalidates stale `odm/etc/selinux/precompiled_sepolicy.sha256` so `init` runs `secilc` at boot against `30.0.cil`, paired with `vbmeta*` `flags = 3`.

---

## Quick Start: Build & Flash

### Host Prerequisites (Windows)
- **Python `3.10+`** (verified on `3.14`), **JDK `17+`** (`javac`, `keytool`), **Android SDK Build-Tools `36.1.0`** (`aapt2`, `d8`, `zipalign`, `apksigner`, `android-36/android.jar`), and **Android NDK** (`aarch64-linux-android31-clang` for JNI helpers).
- **Local `tools/` folder** *(gitignored — download once on a fresh clone; see commands below)*: `tools/erofs/{extract,mkfs,fsck,dump}.erofs.exe`, `tools/jars/{apktool,baksmali-3.0.9,smali-3.0.9}.jar`, `tools/bin/{payload-dumper-go,magiskboot,7za,adb,fastboot}.exe`, `tools/bin/avbtool.py`.

<details>
<summary><b>Fresh-Clone Setup Commands (Python deps, tool layout & keystore)</b></summary>

1. **Install Python dependencies:**
   ```powershell
   pip install fdt lief lz4 zstandard brotli protobuf pycryptodome
   ```
2. **Populate `tools/` (binary tools are not stored in Git):**
   - `tools/bin/`: [`payload-dumper-go`](https://github.com/ssut/payload-dumper-go/releases), `7za.exe` ([7-Zip Extra](https://www.7-zip.org/download.html)), `adb.exe` / `fastboot.exe` ([Android Platform Tools](https://developer.android.com/tools/releases/platform-tools)), `magiskboot.exe` ([Magisk](https://github.com/topjohnwu/Magisk/releases)), [`avbtool.py`](https://android.googlesource.com/platform/external/avb/), `apktool.cmd`.
   - `tools/erofs/`: Windows `erofs-utils` (`extract.erofs.exe`, `mkfs.erofs.exe`, `fsck.erofs.exe`, `dump.erofs.exe` + `cygwin1.dll`).
   - `tools/jars/`: [`apktool.jar`](https://apktool.org/), [`smali-3.0.9.jar` / `baksmali-3.0.9.jar`](https://github.com/google/smali/releases) *(optional RE: [`jadx`](https://github.com/skylot/jadx/releases) in `tools/jadx/`, [`Ghidra`](https://github.com/NationalSecurityAgency/ghidra/releases) in `tools/ghidra_12.2_PUBLIC/`)*.
3. **Prepare local firmware & signing key:**
   - Unpack stock `pipa` base partitions (`vendor`, `odm`, `boot`, `dtbo`, `vbmeta*`, SoC firmware) into `hos3pad6/images/` using `rom_unpack.py`.
   - Generate a platform-replacement signing key if rebuilding APKs/RROs (`work/extras/pipa_release.jks`):
     ```powershell
     keytool -genkeypair -v -keystore work/extras/pipa_release.jks -alias pipakey -keyalg RSA -keysize 2048 -validity 10000 -storepass pipaport123 -keypass pipaport123 -dname "CN=PipaPort,O=Custom,C=US"
     ```
4. **Verify everything passes:** `python scripts/common/check_toolchain.py`

</details>

### Build Pipeline Flow

```mermaid
flowchart LR
    classDef step fill:#0f172a,color:#f8fafc,stroke:#334155
    S1["1. check_toolchain.py<br/>Verify host tools & RE"]:::step --> S2["2. rom_unpack.py<br/>Extract payload / br / super"]:::step --> S3["3. port_pipa*.py<br/>Patch, reconcile SELinux, mkfs.erofs"]:::step --> S4["4. audit_port.py<br/>Check VINTF, AVB, contexts"]:::step --> S5["5. Flash / DSU<br/>flash_windows.ps1 or DSU ZIP"]:::step
```

> [!TIP]
> Omit `--debug-adb` for public release builds so `ro.adb.secure=1` remains enforced and `/product/etc/init/pipa_debug_adb.rc` is excluded.

```powershell
# Step 0: Verify toolchain & inspect any donor ROM
python scripts/common/check_toolchain.py
python scripts/common/rom_unpack.py --input "<donor_rom>" --out "work/donor_images"
python scripts/common/rom_inventory.py --images "work/donor_images"

# Option A — OriginOS 6 (Framework JARs + clean uncompressed EROFS + DSU)
python scripts/originos6/patch_originos6_jars.py
python scripts/originos6/port_pipa_originos6.py --dsu-zip "work/dsu_port_originos6.zip"

# Option B — HyperOS 3 (Base port + PipaCustomisation DSU)
python scripts/hyperos3/port_pipa.py --base "hos3pad6/images" --donor "work/donor_images" --out "work/output_port"
python scripts/hyperos3/build_hos3_dsu.py

# Option C — Lenovo ZUI 17 (Clean compressed EROFS + DSU)
python scripts/zui17/port_pipa_zui17.py --dsu-zip "work/dsu_port_zui17.zip"

# Mandatory Pre-Flash Static Verification
python scripts/common/audit_port.py --port-dir "work/output_port_originos6"   # or output_port / output_port_zui17
```

- **DSU Sideload:** Copy `*_dsu*.zip` to device storage and sideload via Android DSU with **`32 GB`** userdata allocation.
- **Full `fastboot` + `fastbootd` (`flash_windows.ps1`):** Flashes `pipa`'s 22 bootloader/boot/DTBO/AVB images, reboots to `fastbootd`, recreates `_a` dynamic partitions, and flashes `vendor`, `odm`, `system`, `system_ext`, `product`, and `mi_ext`.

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
│   └── coloros-oplus/  # 06-COLOROS-OPLUS16-17-PORT-GUIDE.md (archived ColorOS 16/17 guide)
├── src/                # Custom APKs, Java framework hooks & hardware RRO overlays
└── work/originos6_stage/  # Tracked Java/C/Smali sources for PipaFaceHal, PipaDolby, PipaHalBridge
```

---

## Project 1 — Vivo OriginOS 6 (`DPD2345`)

**Builders:** [`scripts/originos6/port_pipa_originos6.py`](scripts/originos6/port_pipa_originos6.py) · [`scripts/originos6/patch_originos6_jars.py`](scripts/originos6/patch_originos6_jars.py)  
**Engineering Logs:** [`docs/originos6/04-ORIGINOS6-LIVE-FIXES.md`](docs/originos6/04-ORIGINOS6-LIVE-FIXES.md) · [`docs/originos6/05-ORIGINOS6-PROGRESS-AND-NEXT.md`](docs/originos6/05-ORIGINOS6-PROGRESS-AND-NEXT.md)

> **Legend:** `✅ Live Verified` = tested on tablet DSU (`47768419`) · `🛠️ Built (Dec 16)` = integrated in clean release image & `audit_port` passed

| Subsystem | Implemented Solution | Status |
| :--- | :--- | :--- |
| **Init, SELinux & EROFS** | Bypassed `init` `vfcheck()` survival reboot; merged `/oem` & `/vgc`; registered `pipa_release.jks` (`seinfo=platform`); uncompressed `-b 4096` EROFS avoids Linux `5.10` `-EIO` | ✅ Live Verified |
| **SystemUI & Gestures** | Bypassed `UmetripSdk` `SIGKILL`s; pre-granted `BLUETOOTH_*`; fixed `UpSlide.apk` back gesture & Smart Sidebar; fixed `VivoFreeformTaskController` launch NPE | ✅ Live Verified |
| **2D RGB Face Unlock** | `PipaFaceHal` (`services.jar`) + `PipaFaceService` (`com.pipa.facehal`) via C Ashmem JNI (`pipa_shm_jni.c`) + Megvii Face++ (`Live` anti-spoof, AES-256-GCM storage) | ✅ Live Verified |
| **Audio & Dolby Atmos** | Adapted `audio_policy_configuration.xml` + audio engine redirects + `@0x28228` filter bypass; `PipaDolby.apk` M3 UI + `libhwdap.so` + 10-step volume keys | ✅ Audio Live / 🛠️ UI & Volume Built |
| **Camera & Gallery** | Bypassed `IVivoCameraProvider` waits across 6 native offsets; HyperOS 2 `MiuiCamera` `5.1.001260.0` + `MiuiCameraShim` + SDK 36 fixes; updated `VivoGallery.apk` | ✅ Camera Live / 🛠️ Gallery Built |
| **GMS, Gboard & Assistant** | Enabled CN GMS (`VivoPmsImpl`), installed `Phonesky` / `Velvet` / `Gboard`, mapped long-press Power -> Assistant (`SingleKeyGestureDetector`), debloated bloat | ✅ Live Verified / 🛠️ P1 Built |
| **Display, Brightness & DT2W** | Linear ARGB `VivoLightImplImpl`, HBM off (`display_id_*.xml`), wired `ITouchFeature@1.0` (`0x100`) DT2W/DT2S (`PipaHalBridge`, `PowerManagerService`) | 🛠️ Built (Dec 16) |
| **144 Hz, Sleep & Misc** | Prioritized `/product/etc/build.prop` + `pipa_display_props.rc`; locked min refresh floors; capped `AnyMotionDetector`; `BBKLauncher2` `8×5` grid; MTP USB default; OTA blocked | 🛠️ Built (Dec 16) |

<details>
<summary><b>OriginOS 6 Custom Source Trees (`src/` & Tracked `work/originos6_stage/`)</b></summary>

- **Framework Bridge (`PipaHalBridge.smali` & `PipaDolbyBridge.smali`):** `work/originos6_stage/_smali/services/smali/com/pipa/hal/` — one-time defaults init, `ITouchFeature` DT2W toggle, `IMiCharge.setInputSuspendState` charge limit.
- **2D Face Unlock Bridge:** `work/originos6_stage/_pipaface_build/{hal_src,apk_src,native,hal_stubs}` built by `build_pipaface_hal.py` & `build_pipaface_apk.py`.
- **Dolby Atmos & QS Overlays:** `work/originos6_stage/_pipadolby_build/{apk_src,build_pipadolby_apk.py}`.
- **Camera Shims & Hardware RRO:** `src/MiuiCameraShim/` (8 `miui.*` classes inlined into `MiuiCamera.apk`) & `src/PipaOriginHardwareOverlay/` (144 Hz defaults, brightness `8..4095`, non-telephony tablet flags).

</details>

---

## Project 2 — Xiaomi HyperOS 3 (`sheng_eea`)

**Builders:** [`scripts/hyperos3/port_pipa.py`](scripts/hyperos3/port_pipa.py) · [`scripts/hyperos3/build_hos3_dsu.py`](scripts/hyperos3/build_hos3_dsu.py) · [`build_pipa_custom_hos3.ps1`](scripts/hyperos3/build_pipa_custom_hos3.ps1) · [`build_seccenter_overlay.ps1`](scripts/hyperos3/build_seccenter_overlay.ps1)  
**Docs:** [`docs/architecture/01-PORTING-ARCHITECTURE.md`](docs/architecture/01-PORTING-ARCHITECTURE.md) · [`02-PARTITION-PATCH-RECIPE.md`](docs/architecture/02-PARTITION-PATCH-RECIPE.md) · [`03-PORTING-PLAYBOOK.md`](docs/architecture/03-PORTING-PLAYBOOK.md)

| Area | What Is Included |
| :--- | :--- |
| **Native `pipa` Integration** | All 5 Xiaomi-signed `pipa` SDK-34 RROs (`AospFrameworkResOverlay`, `DevicesAndroidOverlay`, `DevicesOverlay`, `MiTelephonyExtResOverlay`, `MiuiFrameworkResOverlay`), `pipa.xml`, dual-panel `display_id_*.xml`, `pipa` `MiuiCamera.apk` |
| **Workstation & Display** | `persist.sys.smartpower.*=144`, `persist.vendor.dfps.level=144`, `background_blur`, `support_ultra_hdr`, `sothx_project_treble_*` workstation/freeform unlocks |
| **`PipaCustomisation` App** | Native Settings entry (`other_personal_settings.xml`): Google Photos spoof, per-app SoC (`SM8750-AB`) & Device spoof (`Pad 7 Ultra`, `15 Ultra`, `ROG 9`, `RedMagic 10 Pro`), `FLAG_SECURE` bypass, VRR/Hz lock, thermal profiles, bypass charging |
| **Overlays & Cleanup** | Fixed `pipa.xml` trailing `<bool>` tags, unlocked `support_dolby` / `support_bt_dolby` / HDR, hid non-functional `GameBird` pill (`PipaSecCenterOverlay`), disabled AOD (`PipaFrameworkOverlay`), preserved `MIUIThemeManagerGlobal` + `KernelSU_Next` |

<details>
<summary><b>HyperOS 3 Builder Options & Source Modules (`src/`)</b></summary>

- `src/PipaCustomisation/` + `src/PipaSpoofHooks/` (`PipaSpoofHooks.java` injects `NEXUS_PRELOAD` / `PIXEL_EXPERIENCE` / `GOOGLE_*` for Photos and per-app `android.os.Build` overrides).
- `src/PipaSettingsOverlay/`, `src/PipaSecCenterOverlay/`, `src/PipaFrameworkOverlay/`.
- `port_pipa.py` flags: `--custom-kernel`, `--remove-apps`, `--add-apks`, `--add-priv-apks`, automatic `fs_config` / `file_contexts` reconciliation (`-zlz4hc` EROFS).

</details>

---

## Project 3 — Lenovo ZUI 17 (`TB320FC_ROW`)

**Builder:** [`scripts/zui17/port_pipa_zui17.py`](scripts/zui17/port_pipa_zui17.py) · **Overlay:** [`src/PipaZuiHardwareOverlay/`](src/PipaZuiHardwareOverlay/)

| Area | What Is Included |
| :--- | :--- |
| **Display & Hardware RRO** | Transplanted `pipa` `display_id_*.xml` + `PipaZuiHardwareOverlay.apk` (`144 Hz` default/peak, auto-brightness `8..4095`, `ro.config.lgsi.*` refresh list `30_60_90_120_144`, tablet flags) |
| **VNDK & Partitions** | Stripped donor `com.android.vndk.v34.apex` (retaining `v30..v33`), generated empty `mi_ext.img` stub for `fstab.qcom`, repacked `system`/`system_ext`/`product` (`-zlz4hc`) |
| **Camera, Custom & Debloat** | Bundled `PipaCustomisation.apk`, `KernelSU.apk`, `MiuiCamera.apk` + `public.libraries-miuicamera.txt`, patched `framework.jar`/`services.jar`, removed prebuilt Google media bloat (`Chrome`, `Drive`, `Gmail2`, `Maps`, `Meet`, `Photos`, `Videos`, `YouTube`, `YTMusic`) |

<details>
<summary><b>ZUI 17 Early Diagnostics Note (`--debug-adb`)</b></summary>

- Passing `--debug-adb` during development injects `pipa_debug_adb.rc` (`persist.sys.zui.dis_adb_auth=true`, `persist.vendor.lgsi.adbdebug=true`) and host `adbkey.pub`. Public builds omit `--debug-adb`.

</details>

---

## Archived Research — ColorOS 16 / OPlus 17

- **Target Tested:** OnePlus Pad 4 Global (`OPD2514_16.0.10.501`, Android 16) + earlier ColorOS 17 image.
- **Outcome:** Booted cleanly to full desktop (`live14`) with Wi-Fi, Bluetooth, Audio, `144 Hz`, Frost Blur, `MiuiCamera`, and KernelSU-Next, then **archived** because SD 8 Elite OPlus donors rely on missing scheduler HALs (`IPerformance`, `IUrcc`, `Hmbird`), leaving app animations sluggish (~`19.8 ms` SurfaceFlinger duration vs `6.94 ms` 144 Hz budget) on Snapdragon 870.
- **Full Bring-Up Handoff:** Every binary offset, `pipa_netbpfload`, SELinux/VINTF bridge, and benchmark is preserved in [`docs/coloros-oplus/06-COLOROS-OPLUS16-17-PORT-GUIDE.md`](docs/coloros-oplus/06-COLOROS-OPLUS16-17-PORT-GUIDE.md).

---

## Caveats & Documentation Index

> [!WARNING]
> **Critical Safety & Debugging Rules:**
> - **Never run `adb shell dumpsys media.camera`** during active camera tests (`ICameraProvider::debug` restarts `pipa`'s `provider@2.4` daemon).
> - **Never unpack AndResGuard APKs onto Windows NTFS** (`res/PHN.xml` vs `res/phn.xml` silently overwrite each other -> `Resources$NotFoundException`). Inject modified `classes*.dex` directly into the original APK ZIP or unpack on Linux.
> - **Never run unquoted recursive `grep` on device `/`** (touching `/dev/sp_kernel` / `/dev/spss_utils` / `/dev/subsys_slpi` crashes Qualcomm subsystems). Use `;` instead of `&&` on Windows PowerShell `5.1`.

> [!NOTE]
> `PipaFaceHal` runs CPU/RGB Megvii Face++ liveness under Android's `CONVENIENCE` biometric tier (`SensorStrength = 0`, `oemStrength = 4095`). Adjust `persist.sys.pipa.face_score` (default `68`) if stricter matching is preferred.

| Document | Purpose |
| :--- | :--- |
| [`docs/00-PROJECT-HISTORY-AND-BASES.md`](docs/00-PROJECT-HISTORY-AND-BASES.md) | Master summary of all 4 ROM families, `hos3pad6` / `4.19.246` / `5.10.404R` bases, `OneUI 8` `boot_2.img` check & release rules |
| [`docs/architecture/01-PORTING-ARCHITECTURE.md`](docs/architecture/01-PORTING-ARCHITECTURE.md) | Base vs donor layering & the 4 Treble/kernel compatibility bridges |
| [`docs/architecture/02-PARTITION-PATCH-RECIPE.md`](docs/architecture/02-PARTITION-PATCH-RECIPE.md) | Partition disposition table, RRO swaps, `pipa.xml`, `display_id_*.xml`, & EROFS rules |
| [`docs/architecture/03-PORTING-PLAYBOOK.md`](docs/architecture/03-PORTING-PLAYBOOK.md) | Toolchain inventory, 3-step porting workflow, & bootloop troubleshooting matrix |
| [`docs/originos6/04-ORIGINOS6-LIVE-FIXES.md`](docs/originos6/04-ORIGINOS6-LIVE-FIXES.md) | Initial Dec 9 OriginOS 6 live bring-up analysis |
| [`docs/originos6/05-ORIGINOS6-PROGRESS-AND-NEXT.md`](docs/originos6/05-ORIGINOS6-PROGRESS-AND-NEXT.md) | Dec 12 OriginOS 6 tracker (live telemetry, P1/P2/144 Hz/sleep fixes, TODOs) |
| [`docs/coloros-oplus/06-COLOROS-OPLUS16-17-PORT-GUIDE.md`](docs/coloros-oplus/06-COLOROS-OPLUS16-17-PORT-GUIDE.md) | Complete ColorOS 16 (`OPD2514`) & OPlus 17 engineering guide & animation analysis |
| [`.agents/skills/pipa-rom-porter/SKILL.md`](.agents/skills/pipa-rom-porter/SKILL.md) | Interactive ROM porting & customization SOP for this workspace |

---

<div align="center">

### Credits & Disclaimer

Built around `hos3pad6` (`pipa` `OS2.0.14.0.UMZCNXM` + `sheng_eea` `OS3.0.2.0.WNXEUXM`), `4.19.246-N0-kernel+` (`KernelSU-Next` + `OrangeFox`), Vivo `DPD2345`, Lenovo `TB320FC_ROW`, and `OnePlus OPD2514`.  
*Flashing unofficial ROMs or disabling AVB (`vbmeta flags=3`) requires an unlocked bootloader and carries standard warranty/data-wipe responsibility.*

</div>
