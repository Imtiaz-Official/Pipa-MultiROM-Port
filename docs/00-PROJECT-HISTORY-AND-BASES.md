# Xiaomi Pad 6 (`pipa`) Multi-ROM Porting Project — Complete History, Bases & Release Reference

This document consolidates the **entire ROM porting history, base/donor inventory, kernel analysis, custom engineering fixes, and release packaging notes** for **Xiaomi Pad 6 (`pipa`, Qualcomm `sm8250` / `kona`, Model `23043RP34C`)** across all four ported OEM ROM families built in this workspace.

---

## 1. Hardware & Immutable Base (`pipa` Vendor Freeze + Kernel)

Xiaomi Pad 6 (`pipa`) shipped on **Android 11 / API 30 VINTF freeze (`target-level="5"`)** with a non-GKI **Linux 4.19** kernel (`8 GB` RAM, `1800x2880` 144 Hz IPS LCD, Adreno 650). All ports in this repository keep `pipa`'s lower layers 100% untouched and boot Android 15/16 upper partitions on top of:

- **Immutable Hardware Partitions (`hos3pad6/images/`, 22 Fastboot + 2 Dynamic):**
  - **Fastboot bootloader/SoC firmware (never modified):** `abl`, `aop`, `bluetooth`, `cmnlib`, `cmnlib64`, `devcfg`, `dsp`, `dtbo`, `featenabler`, `hyp`, `imagefv`, `keymaster`, `modem`, `qupfw`, `tz`, `uefisecapp`, `vendor_boot`, `xbl`, `xbl_config`.
  - **AVB disabled metadata:** `vbmeta.img` and `vbmeta_system.img` patched at byte `123` (`0x7B`) to `0x03` (`flags=3`).
  - **Vendor/ODM freeze (`OS2.0.14.0.UMZCNXM` lineage):** `vendor.img`, `odm.img`.
  - **Kernel & Recovery (`hos3pad6/images/boot.img`):**
    - `4.19.246-N0-kernel+` (`Clang 20.0.0`, `git 13290119`, `#1 SMP PREEMPT`), Boot Header v3, `34,820,096 B` kernel + `OrangeFox` recovery ramdisk.
    - Stock host tablet kernel tested during live DSU sessions (serial `47768419`): **HyperOS `5.10.404R`** (Linux 5.10 `z_erofs` — which requires uncompressed `-b 4096` EROFS on OriginOS 6 to prevent `z_erofs_lz4_decompress -EIO (-5)` on `>4 KB` extents).
- **External Kernel Evaluation (`OneUI 8.0` `boot_2.img` vs `CuriousNom/n0_kernel_pipa` `r2`):**
  - Compared `OneUI 8.0` port `boot_2.img` against `hos3pad6/images/boot.img`: both run `4.19.246-N0-kernel+` with identical `1,918` `IKCONFIG` entries (`PREEMPT`, `eBPF`/`BinderFS` hooks present). `hos3pad6/images/boot.img` is newer (`clang 13290119`, full `34.8 MB` encrypted recovery vs `boot_2.img`'s older `clang 13065274`, `19.9 MB` `encryptable=footer` MIUI recovery). No kernel swap is needed for `hos3pad6`, OriginOS 6, or ZUI 17; `CuriousNom/n0_kernel_pipa` `r2` is an updated KSU/4.19 option for future Linux flash builds.

For the 4 cross-version compatibility bridges (eBPF / `pipa_netbpfload`, VNDK v30 APEX, FCM level 5 VINTF matrix, SELinux `30.0.cil`), see [`architecture/01-PORTING-ARCHITECTURE.md`](architecture/01-PORTING-ARCHITECTURE.md) and [`architecture/02-PARTITION-PATCH-RECIPE.md`](architecture/02-PARTITION-PATCH-RECIPE.md).

---

## 2. Ported ROM Families Summary

| ROM Family | Donor Firmware / Build ID | Android / SDK | EROFS Layout | Builders | Status & Known Notes |
|---|---|---|---|---|---|
| **Vivo OriginOS 6** *(Flagship Port)* | Vivo `DPD2345` (`DPD2345_A_16.2.12.1.W10`) | Android 16 / SDK 36 | Uncompressed (`-b 4096`, supports both `4.19` and `5.10` DSU) | [`scripts/originos6/patch_originos6_jars.py`](../scripts/originos6/patch_originos6_jars.py), [`scripts/originos6/port_pipa_originos6.py`](../scripts/originos6/port_pipa_originos6.py) | Booted, live-verified (`144 Hz`, Wi-Fi, BT, Audio + `PipaDolby`, `MiuiCamera` `5.1`, `PipaFaceHal`/`PipaFaceService` Megvii 2D Face Unlock, GMS, Gboard, Smart Sidebar, KernelSU-Next `v3.4.2`, English overlays). See [`originos6/05-ORIGINOS6-PROGRESS-AND-NEXT.md`](originos6/05-ORIGINOS6-PROGRESS-AND-NEXT.md). |
| **Xiaomi HyperOS 3** *(Pad 6S Pro Base)* | `sheng_eea` (`OS3.0.2.0.WNXEUXM` / `OS3.0.306`) + `pipa` `OS2.0.14.0.UMZCNXM` | Android 16 / SDK 36 | Compressed (`-zlz4hc`) | [`scripts/hyperos3/port_pipa.py`](../scripts/hyperos3/port_pipa.py), [`scripts/hyperos3/build_hos3_dsu.py`](../scripts/hyperos3/build_hos3_dsu.py) | Complete `22`-fastboot + `6`-fastbootd image set (`hos3pad6` + `PipaCustomisation`, `PipaSpoofHooks`, `PipaSettingsOverlay`, `PipaSecCenterOverlay`, `PipaFrameworkOverlay`, PC/Workstation mode, `144 Hz`, Dolby, `MiuiCamera`). |
| **Lenovo ZUI 17** | `TB320FC_ROW` (`ZUI_17.0.356_260601`) | Android 15 / SDK 35 | Compressed (`-zlz4hc`) | [`scripts/zui17/port_pipa_zui17.py`](../scripts/zui17/port_pipa_zui17.py) | Complete fastboot/fastbootd + DSU build with `PipaZuiHardwareOverlay`, `PipaCustomisation`, `MiuiCamera`, `KernelSU-Next`, `Pipa_netbpfload`, and ZUI PC Mode (`ZuiTaskbar`). |
| **ColorOS 16 / OPlus 17** *(Archived / Removed)* | OnePlus Pad 4 Global (`OPD2514_16.0.10.501`) + ColorOS 17 | Android 16 / 17 | Dropped (guide archived) | Removed per user request | Booted to launcher (`live14`) with Wi-Fi, BT, Audio, `144 Hz`, `MiuiCamera`, Frost Blur, and KSU-Next, but dropped because `OPD2514` relies on missing SD 8 Elite OPlus scheduler HALs (`IPerformance`, `IUrcc`, `Hmbird`), causing sluggish ~`19.8 ms` SurfaceFlinger animation jank on SD 870. Full notes in [`coloros-oplus/06-COLOROS-OPLUS16-17-PORT-GUIDE.md`](coloros-oplus/06-COLOROS-OPLUS16-17-PORT-GUIDE.md). |

---

## 3. Clean Release Build Rules & Host Hosting Strategy

1. **No Insecure Debug ADB in Final Releases:**
   - Never pass `--debug-adb` when building release archives. Both [`scripts/originos6/port_pipa_originos6.py`](../scripts/originos6/port_pipa_originos6.py) and [`scripts/zui17/port_pipa_zui17.py`](../scripts/zui17/port_pipa_zui17.py) exclude `/product/etc/init/pipa_debug_adb.rc` and host `adb_keys` unless `--debug-adb` is explicitly passed.
   - Verify with [`scripts/common/audit_port.py`](../scripts/common/audit_port.py) AND `tools\erofs\dump.erofs.exe --cat --path=/etc/init/pipa_debug_adb.rc work\<out>\images\product.img` (note: `--cat` fails cleanly when absent; never rely on `--ls` exit code alone).
2. **File Hosting (`PixelDrain` vs Telegram vs GitHub):**
   - Full ROM release packages (fastboot + DSU `.img`/`.zip` images, ~`5–13 GB` per ROM even when compressed with `7z`) exceed GitHub's `2 GB` release-asset cap and Telegram's `4 GB` Premium cap (`2 GB` free), and fit cleanly under **PixelDrain's `20 GB` single-file limit**.
   - GitHub (`origin/main`) hosts all build scripts, Java/Kotlin/Smali sources, overlays, permission XMLs, and engineering documentation; proprietary `hos3pad6` base dumps, donor ROM partitions, and `work/extras*` binary/keystore packs remain local for Windows or future Linux builds.
3. **Host OS Note (Windows & Future Linux Builds):**
   - Never unpack case-sensitive AndResGuard APKs (e.g., Vivo `SystemUIPlugin.apk`, `BBKLauncher2.apk`, `VivoGallery.apk`, `VivoAssistant.apk`) onto Windows NTFS (`res/PHN.xml` vs `res/phn.xml` collide). Inject rebuilt `classes*.dex` directly into the untouched APK ZIP, or unpack/build on a case-sensitive Linux filesystem (`ext4` / `tmpfs`).
   - Full engineering playbooks live in [`architecture/03-PORTING-PLAYBOOK.md`](architecture/03-PORTING-PLAYBOOK.md), [`originos6/04-ORIGINOS6-LIVE-FIXES.md`](originos6/04-ORIGINOS6-LIVE-FIXES.md), [`originos6/05-ORIGINOS6-PROGRESS-AND-NEXT.md`](originos6/05-ORIGINOS6-PROGRESS-AND-NEXT.md), and [`coloros-oplus/06-COLOROS-OPLUS16-17-PORT-GUIDE.md`](coloros-oplus/06-COLOROS-OPLUS16-17-PORT-GUIDE.md).
