# Partition-by-Partition Porting Recipe (`Donor Pad ROM -> pipa`)

This document details every file swap, property edit, and repack rule discovered in `hos3pad6` so any new Xiaomi Pad HyperOS 3+ donor ROM (such as newer `sheng`, `yudi`, `muyu`, or `uke` builds) can be ported cleanly to **Xiaomi Pad 6 (`pipa`)**.

---

## 1. Golden Rule: Partition Disposition Matrix

| Partition(s) | Source | Action |
| :--- | :--- | :--- |
| `abl`, `aop`, `bluetooth`, `cmnlib`, `cmnlib64`, `devcfg`, `dsp`, `featenabler`, `hyp`, `imagefv`, `keymaster`, `modem`, `qupfw`, `tz`, `uefisecapp`, `xbl`, `xbl_config` | **`pipa` Base (`hos3pad6`)** | **Keep 100% untouched from `pipa`.** Never copy bootloader/TZ/modem images from a donor device (instant hard-brick risk). |
| `boot.img`, `vendor_boot.img`, `dtbo.img` | **`pipa` Base (`hos3pad6`)** | **Keep `hos3pad6` `4.19.246-N0-kernel+` `boot.img`, `vendor_boot.img`, and `dtbo.img`.** Update `boot.img` `OS_VERSION` / `OS_PATCH_LEVEL` header metadata only if required by a newer donor security patch. |
| `vendor.img`, `odm.img` | **`pipa` Base (`hos3pad6`)** | **Keep 100% untouched stock `pipa` `OS2.0.14.0.UMZCNXM` EROFS images.** |
| `vbmeta.img`, `vbmeta_system.img` | **`pipa` Base (`hos3pad6`)** | **Ensure AVB `flags = 3`** (offset `0x78` = `00 00 00 03`, disabling dm-verity and AVB verification). |
| `system_dlkm.img`, `vendor_dlkm.img`, `odm_dlkm.img`, `init_boot.img`, `recovery.img` | **Donor** | **Discard / Do NOT include in `flashall_fastboot*.txt`.** `pipa` uses a non-GKI `4.19` kernel with recovery-in-`boot`. |
| `system.img`, `system_ext.img`, `product.img`, `mi_ext.img` | **Donor Pad ROM** | **Unpack, apply `pipa` transplants & `build.prop` patches below, reconcile `fs_config` / `file_contexts`, and repack with `mkfs.erofs -zlz4hc`.** |

---

## 2. Exact File Transplants & Patches in Donor Partitions

### A. `product.img` (Primary Device Personality & Hardware Adaptation Layer)

1. **Device Feature XML (`/etc/device_features/`):**
   - Remove donor XML(s) (e.g., `/etc/device_features/sheng.xml`).
   - Copy **`pipa.xml`** from `pipa` base into `/etc/device_features/pipa.xml` (`0644`, `u:object_r:system_file:s0`).
   - Key `pipa.xml` capabilities enabled:
     - `is_pad=true`, `support_max_fps=144`, `smart_fps_value=120`, `defaultFps=60`
     - `support_stylus_gesture=true`, `stylus_quick_note=true`, `support_iic_keyboard=true`
     - `support_dolby_version_brighten=true`, `gallery_support_dolby=true`, `support_hdr_enhance=true`

2. **144Hz Dual-Panel Display Configs (`/etc/displayconfig/`):**
   - Remove donor `display_id_*.xml` files and copy `pipa`'s panel configs:
     - `/etc/displayconfig/display_id_4630946808805831297.xml`
     - `/etc/displayconfig/display_id_4630946922172900481.xml`
     - `/etc/displayconfig/common_multi_factor_thermal_brightness_control.xml`
     - `/etc/displayconfig/multi_factor_thermal_brightness_control.xml`

3. **Hardware RRO Overlays (`/overlay/`) — Xiaomi-Signed `pipa` SDK-34 Overlays:**
   - Replace the following 5 donor overlays in `/overlay/` with `pipa`'s stock Xiaomi-signed overlays (forensically identified by `compileSdkVersion="34"` inside `hos3pad6`'s SDK-36 `product.img`):
     1. `/overlay/AospFrameworkResOverlay.apk` *(auto-brightness lux curves, display refresh modes, power/lid behavior)*
     2. `/overlay/DevicesAndroidOverlay.apk` *(screen `rounded_corner_radius = 46.0px`)*
     3. `/overlay/DevicesOverlay.apk` *(SystemUI tablet keyguard PIN pad, statusbar padding, face-unlock geometry)*
     4. `/overlay/MiTelephonyExtResOverlay.apk` *(Wi-Fi-only tablet telephony suppression)*
     5. `/overlay/MiuiFrameworkResOverlay.apk` *(HyperOS framework hardware defaults for `pipa`)*
   - *Why this is clean:* Because these 5 RRO APKs carry official Xiaomi platform signatures matching the donor Xiaomi system, **`services.jar` requires NO signature-verification bypass** (`PackageManagerServiceUtils.compareSignatures` remains 100% stock).

4. **Camera App Compatibility (`/priv-app/MiuiCamera/`):**
   - Replace donor `/priv-app/MiuiCamera/` (which targets newer Xiaomi ISP pipelines and crashes on `sm8250`) with `pipa`'s stock **`/priv-app/MiuiCamera/MiuiCamera.apk`** (+ `oat/arm64/MiuiCamera.{odex,vdex}`, `compileSdkVersion="34"`).

5. **`/etc/build.prop` Mutations:**
   - Keep `ro.product.property_source_order=odm,vendor,product,system_ext,system` so untouched `pipa` `odm` and `vendor` win `ro.product.{model,device,name,marketname}` (`23043RP34C` / `pipa` / `Xiaomi Pad 6`).
   - Patch `ro.product.build.fingerprint` device segment to `pipa`:
     `Xiaomi/pipa/miproduct:<ANDROID_REL>/<BUILD_ID>/<INCREMENTAL>:user/release-keys`
   - Ensure 4K page-size flags for `sm8250` `4.19` kernel:
     - `ro.product.build.16k_page.enabled=false`
     - `ro.product.page_size=4096`
     - `ro.product.cpu.pagesize.max=4096`

---

### B. `system_ext.img` (VNDK Bridge & Tablet Input Stack)

1. **VNDK v30–v34 APEX Verification (`/apex/`):**
   - Check `/apex/com.android.vndk.v30.apex` (and `v31`..`v34`).
   - If the donor omitted `com.android.vndk.v30.apex` (or `v31`–`v33`), inject them from `hos3pad6` `system_ext.img` with mode `0644` and SELinux context `u:object_r:system_file:s0`.
2. **SELinux Mapping (`30.0.cil`):**
   - Verify `/etc/selinux/mapping/30.0.cil` and `/etc/selinux/mapping/30.0.compat.cil` exist. If absent in future Android releases, transplant from `hos3pad6` and verify no removed platform type names remain unresolved.
3. **Tablet Pointer / Stylus / Pogo-Keyboard Configs:**
   - Ensure `/etc/input/stylus_palm_reject_config.json`, `/etc/input/stylus_page_key_bw_config.json`, `/etc/input/keyboards/Vendor_15d9_Product_00a1.conf`, `Vendor_bf01_Product_0040.conf`, `miui-framework-pointer-pad.jar`, and `miui-services-pointer-pad.jar` are preserved (always use a **Xiaomi Pad donor** like `sheng` / `yudi` / `muyu` rather than a phone donor so tablet WindowManager & stylus services exist natively).

---

### C. `system.img` (Core OS, VINTF Level 5, & SELinux Mapping)

1. **VINTF Level 5 Compatibility Matrix:**
   - Ensure `/system/etc/vintf/compatibility_matrix.5.xml` exists (inject from `hos3pad6` if removed in newer AOSP versions).
2. **SELinux API-30 Mapping:**
   - Ensure `/system/etc/selinux/mapping/30.0.cil` and `/system/etc/selinux/mapping/30.0.compat.cil` exist.
3. **`/system/build.prop`:**
   - Confirm `ro.product.property_source_order=odm,vendor,product,system_ext,system`.
4. **32-bit Support Note:**
   - `pipa` (`sm8250`) supports hardware 32-bit execution (`arm64-v8a,armeabi-v7a,armeabi`). If a donor ships 64-bit-only without `/system/lib/` or `.tango` translation, keep `hos3pad6`'s `/system/lib/` + Tango translator or update `abilist` if targeting 64-bit-only.

---

### D. `mi_ext.img` (Regional / EEA / Global Overlay Layer)

*(Note: CN donor ROMs may embed regional files directly in `product` without a separate `mi_ext.img`, or ship a small `mi_ext.img`. For Global/EEA ports, keep or adapt `mi_ext.img`.)*
1. **`/etc/build.prop`:**
   - For Global/EEA builds: set `ro.product.mod_device=pipa_eea_global` (or `pipa_global`) and `ro.miui.build.region=eea` (or `global`).
   - For CN builds without GMS in `mi_ext`: omit `ro.product.mod_device=*_global` or keep empty `mi_ext` stub so `fstab.qcom` (`nofail`) mounts cleanly.
2. **`/etc/init/init.miui.mi_ext.rc`:**
   - Keep `on boot` overlay mounts for `product/usr`, `product/etc/precust_theme`, `system_ext/app`, and `system_ext/priv-app`.

---

## 3. EROFS Repacking & Context Rules (`mkfs.erofs`)

When repacking modified partitions on Windows with `tools/erofs/mkfs.erofs.exe`:
- **Compression & Block Size:** `-zlz4hc -b 4096`
- **Timestamp & UUID:** `-T <unix_epoch> -U 40800000-0000-0000-0000-000000000000`
- **Mount Point & Metadata:**
  - Note: `extract.erofs.exe` automatically generates `<part>_fs_config`, `<part>_file_contexts`, and `<part>_mkfs_options` tuned for its extracted directory layout.
  - **CRITICAL:** Every newly injected file or folder (e.g., `pipa.xml`, `display_id_*.xml`, `MiuiCamera/*`, `com.android.vndk.v30.apex`) **MUST** have matching rows appended to `<part>_fs_config` (`0 0 0755` for dirs, `0 0 0644` for regular files, `0 2000 0755` for `bin/` executables) and regex-escaped rows in `<part>_file_contexts` (`u:object_r:system_file:s0`), otherwise Android SELinux labels them `unlabeled` and blocks access at boot!
  - `scripts/hyperos3/port_pipa.py` automates this `fs_config` + `file_contexts` reconciliation automatically.
