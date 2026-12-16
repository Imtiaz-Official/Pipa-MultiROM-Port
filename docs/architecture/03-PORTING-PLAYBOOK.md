# End-to-End Porting Playbook & Troubleshooting Guide

Use this playbook whenever porting a new ROM to **Xiaomi Pad 6 (`pipa`)** in this workspace.

---

## 1. Fresh-Clone Toolchain Setup (`tools/` & Python Deps)

> Note: Third-party binaries in `tools/` and base firmware in `hos3pad6/` are **excluded from Git** via `.gitignore`. When starting from a fresh clone, install the dependencies below and verify with `python scripts/common/check_toolchain.py`:

```powershell
# 1. Required Python packages
pip install fdt lief lz4 zstandard brotli protobuf pycryptodome

# 2. Generate signing keystore if rebuilding overlays/APKs (optional for pure partition swaps)
keytool -genkeypair -v -keystore work/extras/pipa_release.jks -alias pipakey -keyalg RSA -keysize 2048 -validity 10000 -storepass pipaport123 -keypass pipaport123 -dname "CN=PipaPort,O=Custom,C=US"
```

Place these binaries in `tools/` (`Android SDK Build-Tools 36.1.0`, `NDK`, and `JDK 17+` on host):

| Tool | Location | Purpose |
| :--- | :--- | :--- |
| **`extract.erofs.exe` / `mkfs.erofs.exe` / `dump.erofs.exe` / `fsck.erofs.exe`** | `tools/erofs/` (`v1.9.4`) | Unpack & repack Android EROFS partitions with LZ4/LZ4HC, `fs_config`, and `file_contexts`. |
| **`payload-dumper-go.exe`** | `tools/bin/payload-dumper-go.exe` (`v2.1.0`) | Extract full or incremental OTA `payload.bin` archives across 16 threads. |
| **`magiskboot.exe`** | `tools/bin/magiskboot.exe` | Unpack/repack `boot.img`, `vendor_boot.img`, CPIO ramdisks, and DTBs. |
| **`avbtool.py`** | `tools/bin/avbtool.py` | Inspect/generate `vbmeta.img` & `vbmeta_system.img` with `flags=3` (verity/AVB disabled). |
| **`apktool.cmd` (`3.0.3`)** | `tools/bin/apktool.cmd` | Decode and rebuild RRO overlays (`DevicesOverlay.apk`, `AospFrameworkResOverlay.apk`) & system APKs. |
| **`baksmali-3.0.9.jar` / `smali-3.0.9.jar`** | `tools/jars/` | Bytecode-level Smali patching of `services.jar`, `framework.jar`, and `miui-services.jar`. |
| **`jadx` (`1.5.7`) + REA `jadx-headless-mcp` (`0.8.0`)** | `tools/jadx/` & `tools/jars/` | Decompile and trace Android APKs, DEX, and framework JARs directly via CLI or REA MCP tools. |
| **`Ghidra 12.2` + JDK 25** | `tools/ghidra_12.2_PUBLIC/` | Decompile ARM64 `.so` HALs, bootloaders, and ELF binaries via REA MCP (`open_binary`, `analyze_function`). |
| **Python Libraries (`fdt`, `lief`, `lz4`, `zstandard`, `brotli`, `protobuf`)** | Python `3.14` | Parse/patch `.dtb`/`.dtbo` device trees (`fdt`), shim ELF `.so` `SONAME`/`DT_NEEDED` (`lief`), and decode sparse/`super.img` containers. |
| **`fastboot.exe` / `adb.exe` / `7za.exe`** | `tools/bin/` | Archive unpacking and `fastboot` / `fastbootd` flashing. |

---

## 2. Automated 3-Step Porting Workflow

### Step 1: Unpack the Incoming Donor ROM
Drop your donor ROM (recovery OTA `.zip`, `payload.bin`, fastboot `.tgz`/`.zip`, `super.img`, or folder of `.img` files) into `work/input/` and run:

```powershell
python scripts/common/rom_unpack.py --input "work/input/<donor_rom.zip_or_dir>" --out "work/donor_images"
```
This automatically unpacks archives, dumps `payload.bin`, converts Android sparse images to raw `.img`, splits `super.img` if needed, and outputs clean raw partition images into `work/donor_images/`.

### Step 2: Run the Automated `pipa` Port Builder
Using `hos3pad6/images` (or another stock `pipa` image folder) as `--base` and `work/donor_images` as `--donor`:

```powershell
python scripts/hyperos3/port_pipa.py --base "hos3pad6/images" --donor "work/donor_images" --out "work/output_port"
```
What `port_pipa.py` performs automatically:
1. Refuses any hazardous donor `xbl`/`abl`/`tz`/modem/DLKM crossover and copies `pipa`'s 22 bootloader/boot/DTBO/AVB (`flags=3`) + untouched `vendor.img` & `odm.img` images.
2. Unpacks donor `system.img`, `system_ext.img`, `product.img`, and `mi_ext.img` (or builds a compatible `mi_ext` if the donor is CN-only).
3. Transplants `pipa` hardware files directly from `--base` (`pipa.xml`, `display_id_*.xml`, the 5 Xiaomi-signed `pipa` hardware RRO overlays, stock `pipa` `MiuiCamera`, plus `com.android.vndk.v30..v34.apex`, `compatibility_matrix.5.xml`, and `30.0.cil` mappings if missing in the donor).
4. Patches `build.prop` across `system`, `product`, `system_ext`, and `mi_ext` (`Xiaomi/pipa/...` fingerprint, `4096` page size, `ro.product.property_source_order`, `pipa_eea_global` / `pipa`).
5. Reconciles `<part>_fs_config` and `<part>_file_contexts` for every added/replaced path and repacks EROFS images with `mkfs.erofs.exe -zlz4hc`.
6. Generates `flashall_fastboot.txt`, `flashall_fastbootd.txt`, and `flash_windows.ps1`.

### Step 3: Run Pre-Flash Static Audit
Before flashing to hardware, run the static verifier:

```powershell
python scripts/common/audit_port.py --port-dir "work/output_port"
```
Confirm all checks pass (`PASS`) before flashing.

---

## 3. Bootloop & Bug Troubleshooting Matrix

| Symptom | Root Cause | Fix |
| :--- | :--- | :--- |
| **Kicked straight back to `fastboot` before Mi logo** | AVB verification still active (`vbmeta` `flags != 3`), or corrupted `boot.img` / `dtbo.img`. | Verify `vbmeta.img` and `vbmeta_system.img` byte `123` (`0x7B`) is `0x03` (`audit_port.py` checks this), or flash with `fastboot --disable-verity --disable-verification flash vbmeta vbmeta.img`. |
| **Stuck on static Mi / HyperOS splash, or reboots to recovery within 10s** | First-stage mount failure (`fstab.qcom`), missing `com.android.vndk.v30.apex`, or `secilc` SELinux compile error on `30.0.cil`. | Check `/sys/fs/pstore/console-ramoops-0` in OrangeFox recovery (`adb pull /sys/fs/pstore/`). Ensure `system_ext/apex/com.android.vndk.v30.apex` and `*/etc/selinux/mapping/30.0.cil` exist and have `u:object_r:system_file:s0` contexts. |
| **Stuck on animated HyperOS 3 boot logo (`bootanim` loop)** | VINTF matrix rejection (`target-level="5"` missing `compatibility_matrix.5.xml`), unsigned overlay APK installed without `services.jar` patch, or missing `fs_config`/`file_contexts` entry (`unlabeled` file). | Pull `adb logcat` during boot animation. Look for `vintf`, `PackageManager`, or `avc: denied ... tcontext=u:object_r:unlabeled:s0`. Re-run `port_pipa.py` context reconciliation or patch `services.jar` if custom unsigned APKs were added. |
| **Camera crashes on launch** | Donor `MiuiCamera.apk` expects Leica / Snapdragon 8 Gen 2/3 ISP features unsupported by `pipa` `sm8250` HAL. | Ensure `product/priv-app/MiuiCamera` is transplanted from `pipa` base (`compileSdkVersion=34`) and `pipa.xml` is in `product/etc/device_features/pipa.xml`. |
| **Refresh rate locked at 60Hz or auto-brightness erratic** | Donor `display_id_*.xml` or `AospFrameworkResOverlay.apk` left in `product`. | Verify `pipa`'s `display_id_4630946808805831297.xml`, `display_id_4630946922172900481.xml`, and `AospFrameworkResOverlay.apk` replaced the donor files. |
| **Stylus or Pogo-pin keyboard unresponsive** | Phone donor used instead of Pad donor, or missing `support_stylus_gesture` / `support_iic_keyboard` in `pipa.xml`. | Always prefer a Xiaomi Pad donor (`sheng`, `yudi`, `muyu`, `uke`) and verify `pipa.xml` + `system_ext/framework/miui-*-pointer-pad.jar`. |
