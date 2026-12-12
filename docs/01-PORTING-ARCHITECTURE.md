# HyperOS 3 Porting Architecture — Xiaomi Pad 6 (`pipa`)

This document records the reverse-engineered architecture of the working **HyperOS 3 (`OS3.0.2.0.WNXEUXM`, Android 16 / SDK 36)** port for the **Xiaomi Pad 6 (`pipa`, Model `23043RP34C`, Snapdragon 870 / `sm8250` / `kona`)**, derived directly from static evidence in `hos3pad6/` using REA (`rea-agents` v7.0.0) and EROFS/FDT/boot inspection.

---

## 1. Hybrid Base + Donor Layering Model

Xiaomi Pad 6 (`pipa`) launched on a **Qualcomm `sm8250` (`kona`) non-GKI Linux `4.19` codebase** with **Project Treble FCM Target Level `5` (API 30 / Android 11 vendor freeze)** and official support ending before Android 16 / HyperOS 3.

To run **Android 16 (`SDK 36`) HyperOS 3**, the port combines two official Xiaomi `release-keys` firmware trees:

| Architectural Layer | Source ROM | Partitions | Filesystem / Format | Role |
| :--- | :--- | :--- | :--- | :--- |
| **Upper OS (Donor)** | **Xiaomi Pad 6S Pro 12.4 (`sheng_eea`)** `OS3.0.2.0.WNXEUXM` (`Android 16`, `BP2A.250605.031.A3`, `2026-01-01`) | `system`, `system_ext`, `product`, `mi_ext` | **EROFS** (`4096` block, `lz4hc` + `lz4_0padding`) | Android 16 framework, ART/APEX, HyperOS 3 tablet UI, Workstation mode, GMS/EEA regional layer (`mi_ext`), Pangu split system (`/product/pangu/system`). |
| **Hardware Vendor (Base)** | **Xiaomi Pad 6 (`pipa` CN)** `OS2.0.14.0.UMZCNXM` (`2025-09-28`) | `vendor`, `odm` | **EROFS** *(100% untouched stock `pipa` images; original `2009-01-01` build epoch preserved)* | `sm8250` proprietary HALs, Adreno 650 GPU drivers, camera ISP blobs, audio/Dolby DAX `DAX3_3.6.1.6_r1`, 144Hz panel firmware, pogo-pin keyboard & stylus HALs, `mslg` Linux container rootfs. |
| **Kernel & Recovery (`boot`)** | **Custom `pipa` `sm8250` Kernel + OrangeFox Ramdisk** | `boot` (`200 MB`) | **Android Boot v3** (`OS 16.0.0`, patch `2026-01`, `raw` ARM64 kernel + `gzip` ramdisk) | `Linux 4.19.246-N0-kernel+` (Clang `20.0.0`, built `2026-01-13`) with backported eBPF, BinderFS, and EROFS LZ4, paired with an embedded **OrangeFox Recovery** ramdisk (`pipa` is A/B recovery-in-boot). |
| **First-Stage Mount & DTB** | **`pipa` Stock + OverlayFS `fstab.qcom`** | `vendor_boot` (`100.7 MB`), `dtbo` (`33.5 MB`) | **`VNDRBOOT` v3** + **Qualcomm `DTBO`** | `first_stage_ramdisk/fstab.qcom` (dual `erofs` + `ext4` rules + 17 `mi_ext`/`pangu` OverlayFS mounts), 3 `qcom,kona` SoC DTBs (`msm-id 356`), and 1 `xiaomi pipa` DTBO (`board-id [52, 0]`). |
| **Verified Boot (`AVB0`)** | **`pipa` `OS2.0.13.0.UMZCNXM` Patched** | `vbmeta` (`128 KB`), `vbmeta_system` (`4 KB`) | **`AVB0` (`avbtool 1.2.0`)** | Patched at offset `0x78` (`120`) with **`flags = 3`** (`HASHTREE_DISABLED | VERIFICATION_DISABLED`) so modified `system`/`product`/`boot` images boot without dm-verity traps. |
| **SoC Firmware & Radio** | **`pipa` Stock `sm8250`** | `abl`, `aop`, `bluetooth`, `cmnlib`, `cmnlib64`, `devcfg`, `dsp`, `featenabler`, `hyp`, `imagefv`, `keymaster`, `modem`, `qupfw`, `tz`, `uefisecapp`, `xbl`, `xbl_config` | Qualcomm ELF/MBN, UEFI FV, FAT16/EXT4 PIL | Low-level bootloader chain (`XBL` -> `ABL` LinuxLoader), TrustZone, Hypervisor, and Modem/DSP. **Must NEVER be replaced with donor (`sheng`) files.** |
| **Omitted GKI Partitions** | *(Donor leftovers — DO NOT FLASH)* | `system_dlkm`, `vendor_dlkm` | EROFS (`sheng` GKI modules) | Present in `hos3pad6/images/` as leftover donor files (`ro.product.*_dlkm.device=sheng`), intentionally excluded from `flashall_fastbootd.txt` and `fstab.qcom` because `pipa`'s `4.19` kernel is monolithic. |

---

## 2. The Four Compatibility Bridges (Why Android 16 Boots on API-30 Vendor)

Porting Android 16 (`SDK 36`) onto a `target-level="5"` (`API 30`) `sm8250` vendor + `4.19` kernel succeeds only when all four cross-version bridges are intact:

### Bridge A — Kernel eBPF, BinderFS, & EROFS (`boot.img`)
Stock `pipa` `4.19.157` kernels lack eBPF map/helper features required by Android 15/16 `netbpfload` / `netd`. REA's `inspect_kernel_build_config` (`ev_eb583702...`) confirms `4.19.246-N0-kernel+` enables:
- **eBPF for Android 16:** `CONFIG_BPF=y`, `CONFIG_BPF_SYSCALL=y`, `CONFIG_BPF_JIT=y`, `CONFIG_BPF_JIT_ALWAYS_ON=y`, `CONFIG_CGROUP_BPF=y`, `CONFIG_BPF_EVENTS=y`
- **EROFS + LZ4:** `CONFIG_EROFS_FS=y`, `CONFIG_EROFS_FS_XATTR=y`, `CONFIG_EROFS_FS_SECURITY=y`, `CONFIG_EROFS_FS_ZIP=y`
- **BinderFS & OverlayFS:** `CONFIG_ANDROID_BINDERFS=y`, `CONFIG_OVERLAY_FS=y`, `CONFIG_OVERLAY_FS_REDIRECT_ALWAYS_FOLLOW=y`
- **Xiaomi Scheduler Hooks:** `CONFIG_MIHW=y`, `CONFIG_MI_SCHED=y`, `CONFIG_MI_SCHED_WALT=y`, `CONFIG_METIS_WALT=y`
- **Built-in KernelSU-Next (Manual-Hook, Stealth IKCONFIG):** Raw kernel binary inspection confirms `drivers/kernelsu/allowlist.c`, `241` `KernelSU:` symbols, `KSU_BRANCH` + `KSU_VERSION`, `[ksu_driver]`, `[ksu_fdwrapper]`, and manual hooks (`execve_hook`, `vfs_read_hook`, `input_hook`; `CONFIG_KPROBES` disabled). `CONFIG_KSU` is intentionally omitted from `/proc/config.gz` (`IKCONFIG`), and SUSFS is not compiled in (`0` `susfs` symbols).

### Bridge B — Legacy VNDK v30 Runtime (`system_ext/apex/`)
Because `pipa`'s untouched `vendor.img` targets API 30 (`plat_sepolicy_vers.txt = 30.0`), its 64-bit and 32-bit vendor HALs link against `/apex/com.android.vndk.v30/lib64/*`.
- `system_ext.img` carries **all five legacy VNDK APEX packages**:
  - `/apex/com.android.vndk.v30.apex` *(mandatory for `pipa` vendor)*
  - `/apex/com.android.vndk.v31.apex`
  - `/apex/com.android.vndk.v32.apex`
  - `/apex/com.android.vndk.v33.apex`
  - `/apex/com.android.vndk.v34.apex`
- If a future Android 16/17 donor drops `com.android.vndk.v30.apex`, it **must** be injected into `system_ext/apex/` from `hos3pad6`.

### Bridge C — VINTF FCM Level 5 Matrix (`system/etc/vintf/`)
`vendor/etc/vintf/manifest.xml` declares:
```xml
<manifest version="2.0" type="device" target-level="5">
    <kernel target-level="5"/>
</manifest>
```
`system/etc/vintf/compatibility_matrix.5.xml` (`level="5"`) must remain present in `system/etc/vintf/` so `hwservicemanager` / `servicemanager` VINTF checks accept FCM level 5 HAL declarations.

### Bridge D — Dynamic Boot-Time SELinux CIL Compilation (`30.0.cil`)
- `vendor/etc/selinux/plat_sepolicy_vers.txt` specifies `30.0`.
- Untouched `odm/etc/selinux/precompiled_sepolicy` has `.sha256` hashes from `pipa` HyperOS 2, which intentionally mismatch the Android 16 platform policy hashes.
- During first-stage init, `init` detects the hash mismatch, skips `odm`'s stale `precompiled_sepolicy`, and runs `secilc` at boot to compile:
  - `/system/etc/selinux/plat_sepolicy.cil` + `/system/etc/selinux/mapping/30.0.cil` (+ `30.0.compat.cil`)
  - `/system_ext/etc/selinux/system_ext_sepolicy.cil` + `/system_ext/etc/selinux/mapping/30.0.cil`
  - `/product/etc/selinux/product_sepolicy.cil` + `/product/etc/selinux/mapping/30.0.cil`
  - `/vendor/etc/selinux/vendor_sepolicy.cil` + `plat_pub_versioned.cil`

---

## 3. Xiaomi HyperOS "Pangu" + `mi_ext` OverlayFS Topology

Both `vendor_boot` (`first_stage_ramdisk/fstab.qcom`) and `vendor/etc/fstab.qcom` mount all 6 logical partitions (`erofs` first, `ext4` fallback) and construct a **3-tier OverlayFS stack** (`mi_ext` -> `product/pangu` -> `system`/`product`):

```text
Upper Read-Only Layer 1: /mnt/vendor/mi_ext/{product,system,system_ext}/...  (EEA/Global apps, GMS configs, regional cust_features)
Upper Read-Only Layer 2: /product/pangu/system/{app,priv-app,framework,etc}/ (Xiaomi split-system framework & core apps)
Base  Read-Only Layer 3: /system/... and /product/...                        (AOSP + Xiaomi base OS)
```

Additionally, `/mi_ext/etc/init/init.miui.mi_ext.rc` runs `on boot` to overlay `product/usr`, `product/etc/precust_theme`, `system_ext/app`, and `system_ext/priv-app`. If `mi_ext` is omitted or its overlay directories are missing, regional apps, GMS permissions, and HyperOS extensions fail to appear.
