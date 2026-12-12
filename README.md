<div align="center">

# 📱 OriginOS 6 for Xiaomi Pad 6 (`pipa`)

**Vivo OriginOS 6 (`DPD2345` · Android 16 / SDK 36) Porting Pipeline, HAL Bridges & Framework Tooling for `pipa` (`sm8250`)**

[![Device](https://img.shields.io/badge/Device-Xiaomi%20Pad%206%20(pipa)-1f6feb?style=for-the-badge)](docs/01-PORTING-ARCHITECTURE.md)
[![OS](https://img.shields.io/badge/ROM-OriginOS%206%20(Android%2016%20%2F%20SDK%2036)-0ea5e9?style=for-the-badge)](docs/05-ORIGINOS6-PROGRESS-AND-NEXT.md)
[![Vendor](https://img.shields.io/badge/Vendor-FCM%20Level%205%20(API%2030)-6366f1?style=for-the-badge)](docs/01-PORTING-ARCHITECTURE.md#bridge-c--vintf-fcm-level-5-matrix-systemetcvintf)
[![Kernel](https://img.shields.io/badge/Kernel-4.19.246%20%2B%20KernelSU--Next-10b981?style=for-the-badge)](docs/01-PORTING-ARCHITECTURE.md#bridge-a--kernel-ebpf-binderfs--erofs-bootimg)

*Windows/Python EROFS packer, Smali framework patchers, custom Java/C HAL services, RRO overlays, and reverse-engineering docs.*

[Architecture](docs/01-PORTING-ARCHITECTURE.md) • [Partition Recipe](docs/02-PARTITION-PATCH-RECIPE.md) • [Playbook](docs/03-PORTING-PLAYBOOK.md) • [Progress & Status](docs/05-ORIGINOS6-PROGRESS-AND-NEXT.md)

</div>

---

> [!IMPORTANT]
> **No Firmware Blobs Included:** Proprietary `hos3pad6` / `pipa` vendor images, `DPD2345` donor APKs, compiled `.jar`/`.apk`/`.so` binaries, AI weights, and signing keystores are excluded via [`.gitignore`](.gitignore). Provide your own base & donor images locally to build.

---

## 🧩 Cross-Version Architecture (`SDK 36` on `API 30` Vendor)

Xiaomi Pad 6 (`pipa`, Qualcomm `sm8250` / `kona`) shipped with an **Android 11 (FCM Target Level 5 / API 30)** vendor and a non-GKI **Linux 4.19** kernel. Running **Android 16 OriginOS 6 (`DPD2345_A_16.2.12.1.W10`)** cleanly without touching `pipa`'s stock `vendor`/`odm` relies on four compatibility bridges:

```mermaid
flowchart LR
    D["Donor Upper OS<br/>DPD2345 OriginOS 6 (Android 16 / EROFS)"] --> B2["VNDK v30 APEX<br/>/system_ext/apex"]
    D --> B3["VINTF Level 5 + Optional Matrix<br/>patch_vintf_device_matrix"]
    D --> B4["Dynamic SELinux CIL<br/>secilc + 30.0.cil"]
    B2 --> V["Untouched pipa Base<br/>vendor + odm (API 30 / FCM 5)"]
    B3 --> V
    B4 --> V
    K["4.19.246-N0-kernel+<br/>eBPF • BinderFS • EROFS • KSU-Next"] --> D
    K --> V
```

| Bridge | Component | Purpose |
| :--- | :--- | :--- |
| **A · Kernel** | `4.19.246-N0-kernel+` + OrangeFox ramdisk | Backported eBPF (`netbpfload`), BinderFS, EROFS LZ4, OverlayFS, and built-in KernelSU-Next hooks |
| **B · VNDK** | `/system_ext/apex/com.android.vndk.v30.apex` | Supplies the API-30 native runtime required by `pipa`'s untouched `vendor` HALs |
| **C · VINTF** | `compatibility_matrix.5.xml` + `patch_vintf_device_matrix` | Marks donor-only Vivo/QTI HALs `optional="true"` while preserving `pipa` FCM Level 5 HAL validation |
| **D · SELinux** | Boot-time `secilc` (`30.0.cil` mapping) | Bypasses stale `odm/etc/selinux/precompiled_sepolicy` on hash mismatch and compiles policy cleanly |

---

## ✨ Implemented Features & Fixes

| Area | What Was Built / Patched | Status |
| :--- | :--- | :--- |
| **SystemUI & Gestures** | Bypassed `UmetripSdk` signature `SIGKILL`s; patched `UpSlide` edge back (`BackGestureProcessor.D = 0`), enabled Smart Sidebar (`ro.vivo.software.sidebar=1`), fixed `VivoFreeformTaskController` launch NPE | ✅ Verified |
| **2D RGB Face Unlock** | Custom `PipaFaceHal` (`services.jar`) + `PipaFaceService` (`com.pipa.facehal`) using pure-C Ashmem IPC (`pipa_shm_jni.c`), Megvii Face++ liveness & AES-256-GCM storage (`MegviiEncryptor`) | ✅ Verified |
| **Audio & Media Volume** | Adapted `audio_policy_configuration.xml`, bypassed Vivo's `"AUDIO_STREAM_"` filter `@0x28228` in `lib64/libaudiopolicyenginedefault.so`, plus 10-step volume button control (`VivoAudioServiceExtension`) | ✅ Policy Verified / 📦 Steps Staged |
| **Dolby Atmos (`PipaDolby`)** | Standalone Material 3 `com.pipa.dolby` controller, Direct-Boot persistence & Quick Settings tile (`DolbyTileService` + RROs) driving session `0` `libhwdap.so` | ✅ Live / 📦 M3 UI Staged |
| **Camera & Gallery** | HyperOS 2 non-Leica `MiuiCamera` (`5.1.001260.0`) + `MiuiCameraShim`, SDK 36 `StreamConfigurationMap` & HAL JPEG fix, `patch_cameraserver_binder_hang`, and `VivoGallery` preview launch | ✅ Camera Verified / 📦 Gallery Staged |
| **Google & Debloat** | Enabled CN GMS (`VivoPmsImpl`), unblocked Play Store (`Phonesky`), `Velvet` + `CONTEXTUAL_SEARCH`, `Gboard` default IME, Power → Assistant, stripped `VideoPlayer` / `WPSLauncher` / `Email` | ✅ Verified / 📦 P1 Staged |
| **Brightness & Tap Wake** | Linear ARGB backlight (`VivoLightImplImpl`), bypassed `algo2LcmFloatForId`, fixed `DisplayPowerController` minimum & HBM cap; wired `ITouchFeature` (`0x100`) DT2W/DT2S in `PipaHalBridge` | 📦 Staged |
| **Tablet UI & Localization** | `BBKLauncher2` `8X5` grid (`layoutType=9`) + blurred drawer fix, `VivoCalendar` English holidays/DB/widgets, `SystemUIPlugin` / `VivoAssistant` / `AiTranslate` updates, 3-finger screenshot crash guard | 📦 Staged |
| **144 Hz Fluidity** | Prioritized `/product/etc/build.prop` + `pipa_display_props.rc` SF/VRR flags (`touch_timer=4000`, `idle_timer=4000`, `use_content_detection=false`), blocked `<120 Hz` XML & orientation throttling | 📦 Staged |
| **Auto & Deep Sleep** | One-time `stay_on_while_plugged_in=0` via `PipaHalBridge`, capped `AnyMotionDetector` Doze wake lock (`10s`/`15s`), disabled `/init.vivo.rc` `diag_mdlog` triggers & `debug.sensors.diag_buffer_log` | 📦 Staged |

> **Legend:** `✅ Verified` = tested live on DSU boot (`47768419`) • `📦 Staged` = implemented in scripts/JARs/APKs, ready for next DSU rebuild (see [`docs/05-ORIGINOS6-PROGRESS-AND-NEXT.md`](docs/05-ORIGINOS6-PROGRESS-AND-NEXT.md#3-staged--rebuilt-updates-since-dec-10-ready-for-next-dsu-build)).

---

## 🛠️ Build Workflow (Windows)

<details>
<summary><b>Click to expand build, DSU pack, and audit commands</b></summary>

1. **Check host toolchain** (`mkfs.erofs`, `apktool`, `zipalign`, `apksigner`, Python):
   ```powershell
   python scripts/check_toolchain.py
   ```

2. **Patch & rebuild `services.jar` and `vivo-services.jar`** *(requires staged Smali under `work/originos6_stage/_smali`)*:
   ```powershell
   python scripts/patch_originos6_jars.py
   ```

3. **Pack OriginOS 6 DSU / fastbootd images** *(omit `--trim-dsu` to keep full features and staged apps)*:
   ```powershell
   python scripts/port_pipa_originos6.py --dsu-zip "work/dsu_port_originos6.zip" --debug-adb
   ```

4. **Run pre-flash static audit** *(verifies VINTF, SELinux contexts, overlays, and partition integrity)*:
   ```powershell
   python scripts/audit_port.py --port-dir "work/output_port_originos6"
   ```

</details>

---

## 📂 Repository Layout

```text
├── docs/                                # Architecture, recipes, playbooks & live status logs
│   ├── 01-PORTING-ARCHITECTURE.md       # Hybrid base/donor model & 4 Treble/kernel bridges
│   ├── 02-PARTITION-PATCH-RECIPE.md     # Partition swaps, displayconfig, overlays & EROFS rules
│   ├── 03-PORTING-PLAYBOOK.md           # Step-by-step commands & troubleshooting matrix
│   ├── 04-ORIGINOS6-LIVE-FIXES.md       # Initial Dec 9 OriginOS 6 bring-up notes
│   └── 05-ORIGINOS6-PROGRESS-AND-NEXT.md# Current Dec 12 changelog, verified metrics & TODOs
├── scripts/
│   ├── port_pipa_originos6.py           # Main OriginOS 6 partition & DSU builder
│   ├── patch_originos6_jars.py          # Framework Smali patcher (services + vivo-services)
│   ├── audit_port.py                    # Pre-flash port integrity auditor
│   ├── rom_unpack.py / rom_inventory.py # ROM extraction & app inventory tools
│   └── check_toolchain.py               # Build environment verifier
├── src/
│   ├── MiuiCameraShim/                  # Inlined miui.* compatibility shims for MiuiCamera
│   ├── PipaOriginHardwareOverlay/       # Hardware RRO overlay for pipa on OriginOS 6
│   └── ...                              # Additional pipa overlays & spoof hooks
└── work/originos6_stage/
    ├── _pipaface_build/                 # PipaFaceHal, PipaFaceService (Megvii) & C Ashmem JNI
    ├── _pipadolby_build/                # PipaDolby M3 UI, session-0 engine & QS overlays
    └── _smali/.../pipa/hal/             # PipaHalBridge.smali & PipaDolbyBridge.smali
```

---

## 📚 Documentation

- **[`01-PORTING-ARCHITECTURE.md`](docs/01-PORTING-ARCHITECTURE.md)** — Base vs donor partition layering and the 4 Android 16 / API-30 bridges
- **[`02-PARTITION-PATCH-RECIPE.md`](docs/02-PARTITION-PATCH-RECIPE.md)** — Exact file-level swaps, overlays, `display_id_*.xml`, and `mkfs.erofs` rules
- **[`03-PORTING-PLAYBOOK.md`](docs/03-PORTING-PLAYBOOK.md)** — Automated commands and hardware bring-up troubleshooting
- **[`05-ORIGINOS6-PROGRESS-AND-NEXT.md`](docs/05-ORIGINOS6-PROGRESS-AND-NEXT.md)** — Full Dec 12 changelog, verified DSU telemetry, and pending test checklist
