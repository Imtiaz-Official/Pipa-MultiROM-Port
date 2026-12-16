---
name: pipa-rom-porter
description: Port, unpack, analyze, customize (debloat, custom APKs, Magisk/KernelSU/KSU-Next/SukiSU), patch, repack, and audit HyperOS / Android ROMs for Xiaomi Pad 6 (pipa, sm8250/kona) on Windows using the workspace EROFS/AVB/boot/APK/Smali pipeline and REA (Ghidra 12.2 + JADX MCP). Activate whenever the user supplies a donor or base ROM, asks to port a ROM to pipa, or troubleshoots a pipa port bug.
---

# Xiaomi Pad 6 (`pipa`) ROM Porting Skill

Always read the empirical architecture and file-level recipes before making port changes:
1. [docs/architecture/01-PORTING-ARCHITECTURE.md](../../../docs/architecture/01-PORTING-ARCHITECTURE.md) — Base (`pipa` `sm8250` `OS2.0.14.0.UMZCNXM` + `4.19.246-N0-kernel+`) vs Donor (`sheng` / Pad Android 16 HyperOS 3) architecture & the 4 cross-version bridges (eBPF/BinderFS kernel, VNDK v30 APEX, FCM level 5 VINTF matrix, SELinux `30.0.cil` boot-time compilation).
2. [docs/architecture/02-PARTITION-PATCH-RECIPE.md](../../../docs/architecture/02-PARTITION-PATCH-RECIPE.md) — Exact file swaps, `pipa` SDK-34 Xiaomi-signed overlays, `pipa.xml`, `display_id_*.xml`, `MiuiCamera`, `build.prop` edits, and `mkfs.erofs` context reconciliation rules.
3. [docs/architecture/03-PORTING-PLAYBOOK.md](../../../docs/architecture/03-PORTING-PLAYBOOK.md) — Automated script commands and bootloop/hardware troubleshooting matrix.

## Mandatory Interactive Customization Checkpoint (EVERY ROM Port!)

**NEVER repack a ROM without first asking the user interactively (using the `ask_question` tool!) about debloating, custom additions, framework mods, and root/kernel extras!**

After unpacking the donor ROM (`scripts/common/rom_unpack.py`), ALWAYS run:
```powershell
python scripts/common/rom_inventory.py --images "work/donor_images"
```
Then present the interactive choices via `ask_question` (using `is_multi_select: true` for debloat categories, custom APK additions, and framework Smali mods; `is_multi_select: false` for root/kernel choice) so the user can pick directly in the UI:
1. **Apps to Remove (Debloat):** Present the numbered list of telemetry/ads (`MSA-Global`, `AnalyticsCore`, `MiuiDaemon`, `Joyose`, etc.), preinstalled `data-app`s (`GlobalWPSLITE`, `GoogleNews`, `SmartHome`, `Creation`, etc.), optional Xiaomi apps, and optional Google apps so the user can pick what to strip (`--remove-apps`).
2. **Custom Additions:** Ask if they want to bundle any extra APKs (`--add-apks` for `product/data-app`, `--add-priv-apks` for `product/priv-app`), custom bootanimation, fonts, overlays, or `build.prop` tweaks.
3. **Root & Kernel Solution:** Explicitly ask whether they want:
   - **Unrooted (Stock `4.19.246-N0-kernel+` with OrangeFox Recovery)**
   - **Magisk** (patch `boot.img` ramdisk via `magiskboot` / Magisk APK or flashable zip + optionally preinstall Magisk Manager APK)
   - **KernelSU / KernelSU-Next / SukiSU / SukiSU-Ultra** *(Important `pipa` hardware note: `pipa` runs a non-GKI `4.19` kernel, so KSU / KSU-Next / SukiSU require a `4.19` `pipa` kernel `Image` / AnyKernel3 `.zip` / `boot.img` compiled with KSU + optional SUSFS hooks — pass via `--custom-kernel` to inject directly into `pipa`'s Boot v3 image while preserving OrangeFox recovery, and bundle the matching Manager APK into `product/data-app/`!)*
4. **Optional Framework / System Mods:** Ask if they want `services.jar` / `miui-services.jar` Smali patches (e.g., disable signature verification / CorePatch, disable `FLAG_SECURE` screenshot restriction, Play Integrity / unlimited Google Photos props, etc.) using `tools/jars/{baksmali,smali}-3.0.9.jar` + REA JADX.
   - **CRITICAL Windows NTFS APK Repack Rule:** Vivo/AndResGuard APKs (e.g., `SystemUIPlugin.apk`, `BBKLauncher2.apk`, `VivoCalendar.apk`, `VivoAssistant.apk`, `AiTranslate*.apk`, `VivoGallery.apk`) use **case-sensitive obfuscated `res/*` paths** (`res/PHN.xml` vs `res/phn.xml`). Unpacking `res/` onto case-insensitive Windows NTFS (`apktool d -r` -> `unknown/res/` + `apktool b`) silently overwrites colliding filenames and causes `Resources$NotFoundException` crash-loops! Whenever only `classes*.dex` (or isolated `assets/*`) change, **inject the rebuilt `classes*.dex` directly into the untouched original APK ZIP** (preserving all original `res/*` and `resources.arsc` bytes), `zipalign -P 16 4`, sign with `pipa_release.jks`, and assert `0 missing res/*` against the donor APK.

## Standard Operating Procedure

1. **Verify Toolchain (if uncertain):**
   ```powershell
   python scripts/common/check_toolchain.py
   ```
2. **Unpack Incoming Donor ROM (`.zip`, `.tgz`, `payload.bin`, `.new.dat.br`, `super.img`, sparse `.img`):**
   ```powershell
   python scripts/common/rom_unpack.py --input "<path_to_donor_rom>" --out "work/donor_images"
   ```
3. **Inventory Removable Apps & Ask User for Customizations (Mandatory Checkpoint Above):**
   ```powershell
   python scripts/common/rom_inventory.py --images "work/donor_images"
   ```
4. **Build the Customized `pipa` Port:**
   - Never flash or copy donor bootloader/TZ/modem (`xbl`, `abl`, `tz`, `hyp`, `modem`, `dsp`, etc.) or GKI `*_dlkm` images to `pipa`.
   - Pass user choices (`--remove-apps`, `--add-apks`, `--add-priv-apks`, `--custom-kernel`) to `scripts/hyperos3/port_pipa.py`:
   ```powershell
   python scripts/hyperos3/port_pipa.py --base "hos3pad6/images" --donor "work/donor_images" --out "work/output_port"
   ```
5. **Pre-Flash Audit (Mandatory before declaring a port ready):**
   ```powershell
   python scripts/common/audit_port.py --port-dir "work/output_port"
   ```
