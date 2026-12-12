#!/usr/bin/env python3
"""Automated HyperOS 3+ Donor -> Xiaomi Pad 6 (pipa) Porting Pipeline.

Implements the exact empirical porting blueprint reverse-engineered from hos3pad6:
1. Preserves pipa sm8250 bootloader/TZ/modem/DTBO/vendor_boot/4.19-eBPF boot.img + untouched vendor.img & odm.img.
2. Excludes hazardous donor firmware & unused GKI *_dlkm / init_boot / recovery partitions.
3. Unpacks donor system, system_ext, product, and mi_ext EROFS images.
4. Transplants pipa hardware adaptation files from --base:
   - product/etc/device_features/pipa.xml (removing donor XMLs)
   - product/etc/displayconfig/* (pipa 144Hz dual-panel configs)
   - product/overlay/{AospFrameworkResOverlay,DevicesAndroidOverlay,DevicesOverlay,MiTelephonyExtResOverlay,MiuiFrameworkResOverlay}.apk
   - product/priv-app/MiuiCamera/* (unless --keep-donor-camera)
   - system_ext/apex/com.android.vndk.v30..v34.apex & 30.0.cil (if missing in donor)
   - system/system/etc/vintf/compatibility_matrix.5.xml & 30.0.cil (if missing in donor)
5. Patches build.prop across system, product, system_ext, and mi_ext.
6. Reconciles *_fs_config and *_file_contexts for every added/deleted entry and repacks EROFS with mkfs.erofs -zlz4hc.
7. Enforces AVB flags=3 on vbmeta.img & vbmeta_system.img and writes flashall manifests + Windows flasher script.
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXTRACT_EROFS = ROOT / "tools" / "erofs" / "extract.erofs.exe"
MKFS_EROFS = ROOT / "tools" / "erofs" / "mkfs.erofs.exe"

FASTBOOT_PARTITIONS = [
    "abl", "aop", "bluetooth", "boot", "cmnlib", "cmnlib64", "devcfg", "dsp",
    "dtbo", "featenabler", "hyp", "imagefv", "keymaster", "modem", "qupfw",
    "tz", "uefisecapp", "vbmeta", "vbmeta_system", "vendor_boot", "xbl", "xbl_config",
]
FASTBOOTD_PARTITIONS = ["mi_ext", "odm", "system_ext", "system", "vendor", "product"]

PIPA_PRODUCT_OVERLAYS = [
    "/overlay/AospFrameworkResOverlay.apk",
    "/overlay/DevicesAndroidOverlay.apk",
    "/overlay/DevicesOverlay.apk",
    "/overlay/MiTelephonyExtResOverlay.apk",
    "/overlay/MiuiFrameworkResOverlay.apk",
]


def to_cygpath(p: Path) -> str:
    return os.path.relpath(p.resolve(), ROOT.resolve()).replace("\\", "/")


def run_cmd(cmd: list[str], cwd: Path = ROOT) -> None:
    print("  >", " ".join(str(c) for c in cmd))
    res = subprocess.run([str(c) for c in cmd], cwd=str(cwd))
    if res.returncode != 0:
        raise RuntimeError(f"Command failed ({res.returncode}): {cmd}")


def extract_selective_from_erofs(img_path: Path, part_name: str, rel_target: str, stage_dir: Path, recursive: bool = False) -> Path:
    dest_file = stage_dir / part_name / rel_target.lstrip("/")
    (dest_file if recursive else dest_file.parent).mkdir(parents=True, exist_ok=True)
    cmd = [
        str(EXTRACT_EROFS),
        "-i", to_cygpath(img_path),
        "-X", rel_target,
        *(["-r"] if recursive else []),
        "-f", "-s",
        "-o", to_cygpath(stage_dir),
    ]
    run_cmd(cmd, cwd=ROOT)
    return dest_file


def escape_erofs_context_regex(path_str: str) -> str:
    return re.sub(r"([.+*?^\$()\[\]{}|\\])", r"\\\1", path_str)


def reconcile_erofs_configs(part_name: str, work_root: Path, default_ctx: str = "u:object_r:system_file:s0") -> tuple[Path, Path]:
    part_dir = work_root / part_name
    cfg_dir = work_root / "config"
    fs_cfg_path = cfg_dir / f"{part_name}_fs_config"
    fc_ctx_path = cfg_dir / f"{part_name}_file_contexts"

    existing_fs: dict[str, str] = {}
    for line in fs_cfg_path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            existing_fs[line.split()[0]] = line

    existing_fc: dict[str, str] = {}
    for line in fc_ctx_path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            existing_fc[line.split()[0]] = line

    actual_paths: list[tuple[str, bool]] = [("/", True)]
    for root, dirs, files in os.walk(part_dir):
        dirs.sort()
        files.sort()
        rel_root = Path(root).relative_to(part_dir).as_posix()
        prefix = "" if rel_root == "." else f"/{rel_root}"
        for d in dirs:
            actual_paths.append((f"{prefix}/{d}", True))
        for fn in files:
            actual_paths.append((f"{prefix}/{fn}", False))

    new_fs_lines = []
    new_fc_lines = []
    seen_fs = set()
    for p, is_dir in actual_paths:
        if p in seen_fs:
            continue
        seen_fs.add(p)
        if p in existing_fs:
            new_fs_lines.append(existing_fs[p])
        else:
            is_bin = "/bin/" in p or "/xbin/" in p
            uid, gid, mode = (0, 2000 if (is_dir and p.endswith(("/bin", "/xbin"))) or is_bin else 0, "0755" if (is_dir or is_bin) else "0644")
            new_fs_lines.append(f"{p} {uid} {gid} {mode}")

        esc = "/" if p == "/" else escape_erofs_context_regex(p)
        if esc in existing_fc:
            new_fc_lines.append(existing_fc[esc])
        else:
            ctx = "u:object_r:rootfs:s0" if (part_name == "system" and p.count("/") == 1) else default_ctx
            new_fc_lines.append(f"{esc} {ctx}")

    fs_cfg_path.write_text("\n".join(new_fs_lines) + "\n", encoding="utf-8", newline="\n")
    fc_ctx_path.write_text("\n".join(new_fc_lines) + "\n", encoding="utf-8", newline="\n")
    return fs_cfg_path, fc_ctx_path


def patch_build_prop(prop_file: Path, part_name: str, region: str) -> None:
    if not prop_file.exists():
        return
    lines = prop_file.read_text(encoding="utf-8", errors="replace").splitlines()
    product_overrides = {
        "persist.sys.smartpower.limit.normal.max.refresh.rate.support": "144",
        "persist.sys.smartpower.limit.max.refresh.rate": "144",
        "persist.vendor.dfps.level": "144",
        "vendor.zram.disable": "0",
        "persist.sys.spc.protect.critical.count": "3",
        "ro.sys.fw.bg_apps_limit": "48",
        "persist.sys.advanced_visual_release": "3",
        "persist.sys.background_blur_supported": "true",
        "persist.sys.background_blur_status_default": "true",
        "ro.vendor.audio.game.effect": "true",
        "ro.vendor.audio.surround.headphone.only": "false",
        "persist.sys.support_ultra_hdr": "true",
        "ro.miui.shell_anim_enable_fcb": "true",
        "debug.config.media.video.ais.support": "true",
        "debug.game.video.speed": "true",
        "debug.game.video.support": "true",
        "persist.sys.transition_rt.enable": "true",
        "persist.sys.transition_beginSchedThreads.enable": "true",
        "persist.miui.extm.daily_flush_count_adj": "1",
        "ro.config.sothx_project_treble_support_magic_window_fix": "true",
        "ro.config.sothx_project_treble_support_cvw_full": "true",
        "ro.config.sothx_project_treble_cvw_full_version": "2",
        "ro.config.sothx_project_treble_support_disable_resize_black_list": "true",
        "ro.config.sothx_project_treble_disable_resize_black_list_version": "1",
        "ro.config.sothx_project_treble_support_default_desktop_mode_max_freeform_count": "true",
        "ro.config.sothx_project_treble_default_desktop_mode_max_freeform_count_version": "1",
        "ro.config.sothx_project_treble_support_miui_desktop_mode_max_freeform_count": "true",
        "ro.config.sothx_project_treble_miui_desktop_mode_max_freeform_count_version": "1",
        "ro.config.sothx_project_treble_support_disable_freeform_bottom_caption": "true",
        "ro.config.sothx_project_treble_disable_freeform_bottom_caption_version": "1",
    }
    seen_product_keys: set[str] = set()
    out = []
    has_prop_order = False
    has_16k = False
    for line in lines:
        key = line.split("=", 1)[0] if "=" in line else ""
        if line.startswith("ro.product.property_source_order="):
            out.append("ro.product.property_source_order=odm,vendor,product,system_ext,system")
            has_prop_order = True
        elif re.match(r"^ro\.(product\.)?build\.fingerprint=", line):
            k, v = line.split("=", 1)
            # Rewrite Xiaomi/<donor>/<target>:... -> Xiaomi/pipa/<target>:...
            v_patched = re.sub(r"^([^/]+)/[^/]+/", r"\1/pipa/", v)
            out.append(f"{k}={v_patched}")
        elif line.startswith("ro.product.build.16k_page.enabled="):
            out.append("ro.product.build.16k_page.enabled=false")
            has_16k = True
        elif line.startswith("ro.product.page_size="):
            out.append("ro.product.page_size=4096")
        elif line.startswith("ro.product.cpu.pagesize.max="):
            out.append("ro.product.cpu.pagesize.max=4096")
        elif part_name == "mi_ext" and line.startswith("ro.product.mod_device="):
            mod = "pipa_eea_global" if region == "eea" else ("pipa_global" if region == "global" else "pipa")
            out.append(f"ro.product.mod_device={mod}")
        elif part_name == "product" and key in product_overrides:
            if key not in seen_product_keys:
                out.append(f"{key}={product_overrides[key]}")
                seen_product_keys.add(key)
        else:
            out.append(line)

    if part_name in ("system", "product") and not has_prop_order:
        out.append("ro.product.property_source_order=odm,vendor,product,system_ext,system")
    if part_name == "product":
        if not has_16k:
            out.extend([
                "ro.product.build.16k_page.enabled=false",
                "ro.product.page_size=4096",
                "ro.product.cpu.pagesize.max=4096",
            ])
        for k, v in product_overrides.items():
            if k not in seen_product_keys:
                out.append(f"{k}={v}")
    prop_file.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")


def enforce_vbmeta_disable_flags(vbmeta_path: Path) -> None:
    data = bytearray(vbmeta_path.read_bytes())
    assert data[:4] == b"AVB0", f"Invalid AVB0 header in {vbmeta_path}"
    data[120:124] = b"\x00\x00\x00\x03"  # HASHTREE_DISABLED | VERIFICATION_DISABLED
    vbmeta_path.write_bytes(bytes(data))


def remove_selected_apps(donor_unpack: Path, app_names: list[str]) -> list[str]:
    removed = []
    targets = {a.strip() for a in app_names if a.strip()}
    if not targets:
        return removed
    search_roots = [
        donor_unpack / "system" / "system" / "app",
        donor_unpack / "system" / "system" / "priv-app",
        donor_unpack / "system_ext" / "app",
        donor_unpack / "system_ext" / "priv-app",
        donor_unpack / "product" / "app",
        donor_unpack / "product" / "priv-app",
        donor_unpack / "product" / "data-app",
        donor_unpack / "product" / "pangu" / "system" / "app",
        donor_unpack / "product" / "pangu" / "system" / "priv-app",
        donor_unpack / "mi_ext" / "product" / "app",
        donor_unpack / "mi_ext" / "product" / "priv-app",
        donor_unpack / "mi_ext" / "product" / "data-app",
        donor_unpack / "mi_ext" / "system_ext" / "app",
        donor_unpack / "mi_ext" / "system_ext" / "priv-app",
    ]
    for sr in search_roots:
        if not sr.exists():
            continue
        for name in targets:
            cand = sr / name
            if cand.exists() and cand.is_dir():
                shutil.rmtree(cand)
                removed.append(str(cand.relative_to(donor_unpack)))
    return removed


def inject_extra_apks(donor_unpack: Path, apk_sources: list[Path], target_bucket: str = "data-app") -> list[str]:
    added = []
    dest_base = donor_unpack / "product" / target_bucket
    dest_base.mkdir(parents=True, exist_ok=True)
    for src in apk_sources:
        files = list(src.glob("*.apk")) if src.is_dir() else ([src] if src.is_file() and src.suffix.lower() == ".apk" else [])
        for apk in files:
            app_dir = dest_base / apk.stem
            app_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(apk, app_dir / apk.name)
            added.append(f"product/{target_bucket}/{apk.stem}/{apk.name}")
    return added


def replace_boot_kernel(boot_img: Path, custom_kernel: Path) -> None:
    """Replace the raw ARM64 kernel inside pipa's Boot v3 image (e.g. for KSU / KSU-Next / SukiSU)
    while keeping OrangeFox recovery ramdisk and Boot v3 OS 16.0.0 header intact."""
    magiskboot = ROOT / "tools" / "bin" / "magiskboot.exe"
    stage = boot_img.parent / "_boot_repack"
    shutil.rmtree(stage, ignore_errors=True)
    stage.mkdir(parents=True, exist_ok=True)
    tmp_boot = stage / "boot.img"
    shutil.copy2(boot_img, tmp_boot)
    run_cmd([str(magiskboot), "unpack", "boot.img"], cwd=stage)

    if custom_kernel.suffix.lower() == ".zip":
        # AnyKernel3 zip: extract Image / Image.gz-dtb / Image.gz
        seven_zip = ROOT / "tools" / "bin" / "7za.exe"
        ak = stage / "ak3"
        ak.mkdir(parents=True, exist_ok=True)
        run_cmd([str(seven_zip), "x", str(custom_kernel), f"-o{ak}", "-y"], cwd=stage)
        cands = [p for p in ak.rglob("Image*") if p.is_file()]
        if not cands:
            raise FileNotFoundError(f"No kernel Image* found inside {custom_kernel}")
        shutil.copy2(cands[0], stage / "kernel")
    elif custom_kernel.name.endswith(".img"):
        # Extract kernel out of supplied boot.img
        kstage = stage / "donor_boot"
        kstage.mkdir(parents=True, exist_ok=True)
        shutil.copy2(custom_kernel, kstage / "boot.img")
        run_cmd([str(magiskboot), "unpack", "boot.img"], cwd=kstage)
        shutil.copy2(kstage / "kernel", stage / "kernel")
    else:
        shutil.copy2(custom_kernel, stage / "kernel")

    run_cmd([str(magiskboot), "repack", "boot.img", "new-boot.img"], cwd=stage)
    shutil.copy2(stage / "new-boot.img", boot_img)
    shutil.rmtree(stage, ignore_errors=True)


def main() -> int:
    ap = argparse.ArgumentParser(description="Port a Xiaomi Pad HyperOS 3+ donor ROM to Xiaomi Pad 6 (pipa).")
    ap.add_argument("--base", default=str(ROOT / "hos3pad6" / "images"), help="Base pipa raw images folder")
    ap.add_argument("--donor", required=True, help="Donor raw images folder (from rom_unpack.py)")
    ap.add_argument("--out", required=True, help="Output directory for the finished pipa port")
    ap.add_argument("--region", choices=["auto", "eea", "global", "cn"], default="auto")
    ap.add_argument("--keep-donor-camera", action="store_true", help="Do not replace MiuiCamera with pipa stock")
    ap.add_argument("--remove-apps", default="", help="Comma-separated app folder names (or path to newline list) to debloat")
    ap.add_argument("--add-apks", action="append", default=[], help="APK file or directory of APKs to preinstall into product/data-app (repeatable)")
    ap.add_argument("--add-priv-apks", action="append", default=[], help="APK file or directory of APKs to install into product/priv-app (repeatable)")
    ap.add_argument("--add-overlays", action="append", default=[], help="RRO overlay APK file to install into product/overlay/ (repeatable)")
    ap.add_argument("--custom-kernel", default="", help="Optional KSU / KSU-Next / SukiSU kernel Image, AnyKernel3 .zip, or boot.img to inject into pipa boot.img")
    ap.add_argument("--patched-services-jar", default="", help="Optional patched services.jar to replace system/system/framework/services.jar (cleans stale oat/fsv_meta)")
    ap.add_argument("--patched-framework-jar", default="", help="Optional patched framework.jar to replace system/system/framework/framework.jar (cleans boot-framework oat/vdex)")
    ap.add_argument("--patched-camera", default="", help="Optional patched MiuiCamera.apk to install into product/priv-app/MiuiCamera/ (cleans stale oat/fsv_meta)")
    ap.add_argument("--add-privapp-perm", action="append", default=[], help="Priv-app permissions XML file to copy into product/etc/permissions/ (repeatable)")
    ap.add_argument("--dsu-zip", default="", help="Optional output path for a DSU Sideloader ZIP (merges mi_ext into system/system_ext/product)")
    ap.add_argument("--dry-run", action="store_true", help="Validate inputs and print porting plan without repacking")
    args = ap.parse_args()

    base_dir = Path(args.base).resolve()
    donor_dir = Path(args.donor).resolve()
    out_dir = Path(args.out).resolve()
    out_imgs = out_dir / "images"

    required_base = [p for p in FASTBOOT_PARTITIONS] + ["vendor", "odm", "product", "system_ext", "system"]
    missing_base = [p for p in required_base if not (base_dir / f"{p}.img").exists()]
    if missing_base:
        raise FileNotFoundError(f"Base directory {base_dir} is missing required pipa images: {missing_base}")

    missing_donor = [p for p in ("system", "system_ext", "product") if not (donor_dir / f"{p}.img").exists()]
    if missing_donor:
        raise FileNotFoundError(f"Donor directory {donor_dir} is missing upper OS images: {missing_donor}")

    has_donor_mi_ext = (donor_dir / "mi_ext.img").exists()
    print("=== Pipa Automated Port Plan ===")
    print(f"  Base (pipa hardware): {base_dir}")
    print(f"  Donor (upper OS)    : {donor_dir} (mi_ext={'donor' if has_donor_mi_ext else 'from-base'})")
    print(f"  Output port package : {out_dir}")
    if args.dry_run:
        print("\n[DRY-RUN] Inputs verified. Ready to execute full port.")
        return 0

    out_imgs.mkdir(parents=True, exist_ok=True)
    stage = out_dir / "_work_stage"
    donor_unpack = stage / "donor"
    base_extract = stage / "base_pipa"
    shutil.rmtree(stage, ignore_errors=True)
    donor_unpack.mkdir(parents=True, exist_ok=True)
    base_extract.mkdir(parents=True, exist_ok=True)

    # 1. Copy untouched pipa firmware, boot, vendor_boot, dtbo, vendor, odm, and patch vbmeta*
    print("\n[1/5] Copying untouched pipa firmware, kernel/boot, vendor, odm, and AVB images...")
    for p in FASTBOOT_PARTITIONS + ["vendor", "odm"]:
        shutil.copy2(base_dir / f"{p}.img", out_imgs / f"{p}.img")
    enforce_vbmeta_disable_flags(out_imgs / "vbmeta.img")
    enforce_vbmeta_disable_flags(out_imgs / "vbmeta_system.img")
    if args.custom_kernel:
        ck = Path(args.custom_kernel).resolve()
        print(f"  [Kernel] Injecting custom KSU/SukiSU/custom kernel into boot.img: {ck}")
        replace_boot_kernel(out_imgs / "boot.img", ck)

    # 2. Extract needed pipa hardware adaptation files from base
    print("\n[2/5] Extracting pipa hardware overlays, device_features, displayconfig, VNDK, and VINTF from base...")
    extract_selective_from_erofs(base_dir / "product.img", "product", "/etc/device_features/pipa.xml", base_extract)
    extract_selective_from_erofs(base_dir / "product.img", "product", "/etc/displayconfig", base_extract, recursive=True)
    for ov in PIPA_PRODUCT_OVERLAYS:
        extract_selective_from_erofs(base_dir / "product.img", "product", ov, base_extract)
    if not args.keep_donor_camera and not args.patched_camera:
        extract_selective_from_erofs(base_dir / "product.img", "product", "/priv-app/MiuiCamera", base_extract, recursive=True)
    extract_selective_from_erofs(base_dir / "product.img", "product", "/app/Biometric", base_extract, recursive=True)
    extract_selective_from_erofs(base_dir / "system_ext.img", "system_ext", "/apex", base_extract, recursive=True)
    extract_selective_from_erofs(base_dir / "system_ext.img", "system_ext", "/etc/selinux/mapping", base_extract, recursive=True)
    extract_selective_from_erofs(base_dir / "system.img", "system", "/system/etc/vintf/compatibility_matrix.5.xml", base_extract)
    extract_selective_from_erofs(base_dir / "system.img", "system", "/system/etc/selinux/mapping", base_extract, recursive=True)

    # 3. Unpack donor upper partitions
    upper_parts = ["system", "system_ext", "product"] + (["mi_ext"] if has_donor_mi_ext else [])
    if not has_donor_mi_ext:
        shutil.copy2(base_dir / "mi_ext.img", out_imgs / "mi_ext.img")

    print(f"\n[3/5] Unpacking donor EROFS partitions: {upper_parts}...")
    for p in upper_parts:
        run_cmd([
            str(EXTRACT_EROFS),
            "-i", to_cygpath(donor_dir / f"{p}.img"),
            "-x", "-f", "-T16",
            "-o", to_cygpath(donor_unpack),
        ])

    # 4. Apply transplants & build.prop patches
    print("\n[4/5] Applying pipa hardware transplants & build.prop patches...")
    # Product transplants
    prod_root = donor_unpack / "product"
    df_dir = prod_root / "etc" / "device_features"
    if df_dir.exists():
        for xml in df_dir.glob("*.xml"):
            xml.unlink()
    df_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(base_extract / "product" / "etc" / "device_features" / "pipa.xml", df_dir / "pipa.xml")

    dc_dir = prod_root / "etc" / "displayconfig"
    shutil.rmtree(dc_dir, ignore_errors=True)
    shutil.copytree(base_extract / "product" / "etc" / "displayconfig", dc_dir)

    for ov in PIPA_PRODUCT_OVERLAYS:
        src_ov = base_extract / "product" / ov.lstrip("/")
        dst_ov = prod_root / ov.lstrip("/")
        dst_ov.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_ov, dst_ov)

    if not args.keep_donor_camera and not args.patched_camera:
        cam_dst = prod_root / "priv-app" / "MiuiCamera"
        shutil.rmtree(cam_dst, ignore_errors=True)
        shutil.copytree(base_extract / "product" / "priv-app" / "MiuiCamera", cam_dst)
    if args.patched_camera:
        pcam = Path(args.patched_camera).resolve()
        cam_dst = prod_root / "priv-app" / "MiuiCamera"
        shutil.rmtree(cam_dst, ignore_errors=True)
        cam_dst.mkdir(parents=True, exist_ok=True)
        shutil.copy2(pcam, cam_dst / "MiuiCamera.apk")
        print(f"  [Camera] Installed patched MiuiCamera.apk ({pcam.stat().st_size} B) into product/priv-app/MiuiCamera/")

    bio_src = base_extract / "product" / "app" / "Biometric" / "Biometric.apk"
    bio_dst = prod_root / "app" / "Biometric" / "Biometric.apk"
    if bio_src.is_file() and not bio_dst.exists():
        bio_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(bio_src, bio_dst)
        print(f"  [Biometric] Transplanted Biometric.apk ({bio_src.stat().st_size} B) for Face Unlock")

    # system_ext VNDK v30..v34 & 30.0.cil fallback injection
    sext_root = donor_unpack / "system_ext"
    for vndk in (base_extract / "system_ext" / "apex").glob("com.android.vndk.v*.apex"):
        dst_v = sext_root / "apex" / vndk.name
        if not dst_v.exists():
            dst_v.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(vndk, dst_v)
    for cil in (base_extract / "system_ext" / "etc" / "selinux" / "mapping").glob("30.0*.cil"):
        dst_c = sext_root / "etc" / "selinux" / "mapping" / cil.name
        if not dst_c.exists():
            dst_c.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(cil, dst_c)

    # system VINTF level 5 & 30.0.cil fallback injection
    sys_root = donor_unpack / "system" / "system"
    cm5_dst = sys_root / "etc" / "vintf" / "compatibility_matrix.5.xml"
    if not cm5_dst.exists():
        cm5_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(base_extract / "system" / "system" / "etc" / "vintf" / "compatibility_matrix.5.xml", cm5_dst)
    for cil in (base_extract / "system" / "system" / "etc" / "selinux" / "mapping").glob("30.0*.cil"):
        dst_c = sys_root / "etc" / "selinux" / "mapping" / cil.name
        if not dst_c.exists():
            dst_c.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(cil, dst_c)

    region = args.region
    if region == "auto":
        mi_prop = (donor_unpack / "mi_ext" / "etc" / "build.prop")
        txt = mi_prop.read_text(encoding="utf-8", errors="ignore") if mi_prop.exists() else ""
        region = "eea" if "eea" in txt.lower() else ("global" if "global" in txt.lower() else "cn")

    patch_build_prop(donor_unpack / "system" / "system" / "build.prop", "system", region)
    patch_build_prop(donor_unpack / "system_ext" / "etc" / "build.prop", "system_ext", region)
    patch_build_prop(donor_unpack / "product" / "etc" / "build.prop", "product", region)
    if has_donor_mi_ext:
        patch_build_prop(donor_unpack / "mi_ext" / "etc" / "build.prop", "mi_ext", region)

    # Optional user debloat & APK additions
    if args.remove_apps:
        rem_path = Path(args.remove_apps)
        rem_list = rem_path.read_text(encoding="utf-8").splitlines() if rem_path.is_file() else args.remove_apps.split(",")
        removed = remove_selected_apps(donor_unpack, rem_list)
        print(f"  [Debloat] Removed {len(removed)} app directories: {removed}")
    if args.add_apks:
        added = inject_extra_apks(donor_unpack, [Path(x).resolve() for x in args.add_apks], target_bucket="data-app")
        print(f"  [Add APKs] Added to product/data-app: {added}")
    if args.add_priv_apks:
        added_p = inject_extra_apks(donor_unpack, [Path(x).resolve() for x in args.add_priv_apks], target_bucket="priv-app")
        print(f"  [Add Priv-APKs] Added to product/priv-app: {added_p}")
    if args.add_overlays:
        ov_dir = donor_unpack / "product" / "overlay"
        ov_dir.mkdir(parents=True, exist_ok=True)
        for ov in args.add_overlays:
            ovp = Path(ov).resolve()
            if ovp.is_file():
                shutil.copy2(ovp, ov_dir / ovp.name)
                print(f"  [Overlay] Installed {ovp.name} into product/overlay/")
    if args.add_privapp_perm:
        perm_dir = donor_unpack / "product" / "etc" / "permissions"
        perm_dir.mkdir(parents=True, exist_ok=True)
        for px in args.add_privapp_perm:
            pxp = Path(px).resolve()
            if pxp.is_file():
                shutil.copy2(pxp, perm_dir / pxp.name)
                print(f"  [Permissions] Installed {pxp.name} into product/etc/permissions/")
    if args.patched_services_jar:
        psvc = Path(args.patched_services_jar).resolve()
        fw_dir = donor_unpack / "system" / "system" / "framework"
        shutil.copy2(psvc, fw_dir / "services.jar")
        (fw_dir / "services.jar.fsv_meta").unlink(missing_ok=True)
        oat64 = fw_dir / "oat" / "arm64"
        for stale in ("services.art", "services.art.fsv_meta", "services.odex", "services.odex.fsv_meta", "services.vdex", "services.vdex.fsv_meta"):
            (oat64 / stale).unlink(missing_ok=True)
        print(f"  [Framework] Installed patched services.jar ({psvc.stat().st_size} B) and cleared stale oat/fsv_meta")
    if args.patched_framework_jar:
        pfw = Path(args.patched_framework_jar).resolve()
        fw_dir = donor_unpack / "system" / "system" / "framework"
        shutil.copy2(pfw, fw_dir / "framework.jar")
        (fw_dir / "framework.jar.fsv_meta").unlink(missing_ok=True)
        for bf in list(fw_dir.glob("boot-framework.*")) + list((fw_dir / "arm").glob("boot-framework.*")) + list((fw_dir / "arm64").glob("boot-framework.*")):
            bf.unlink(missing_ok=True)
        print(f"  [Framework] Installed patched framework.jar ({pfw.stat().st_size} B) and cleared boot-framework artifacts")

    # 5. Reconcile configs & repack EROFS
    print("\n[5/5] Reconciling fs_config/file_contexts and repacking EROFS images with lz4hc...")
    epoch = str(int(time.time()))
    for p in upper_parts:
        fs_cfg, fc_ctx = reconcile_erofs_configs(p, donor_unpack)
        uuid = "40803400-0000-0000-0000-000000000000" if p == "product" else "40800000-0000-0000-0000-000000000000"
        run_cmd([
            str(MKFS_EROFS),
            "-zlz4hc", "-b", "4096",
            "-T", epoch,
            "-U", uuid,
            f"--fs-config-file={to_cygpath(fs_cfg)}",
            f"--file-contexts={to_cygpath(fc_ctx)}",
            to_cygpath(out_imgs / f"{p}.img"),
            to_cygpath(donor_unpack / p),
        ])

    # Write manifests & helper script
    (out_dir / "flashall_fastboot.txt").write_text(
        "\n".join(["codename:pipa", *FASTBOOT_PARTITIONS]), encoding="utf-8", newline="\r\n"
    )
    (out_dir / "flashall_fastbootd.txt").write_text(
        "\n".join(["codename:pipa", *FASTBOOTD_PARTITIONS]), encoding="utf-8", newline="\r\n"
    )
    fb_exe = ROOT / "tools" / "bin" / "fastboot.exe"
    ps_script = [
        "$ErrorActionPreference = 'Stop'",
        f"$fb = '{fb_exe}'",
        "$imgDir = Join-Path $PSScriptRoot 'images'",
        "Write-Host '=== Flashing Bootloader Partitions (Fastboot) ==='",
        *[f"& $fb flash {p} (Join-Path $imgDir '{p}.img')" for p in FASTBOOT_PARTITIONS if p not in ("vbmeta", "vbmeta_system")],
        "& $fb --disable-verity --disable-verification flash vbmeta (Join-Path $imgDir 'vbmeta.img')",
        "& $fb --disable-verity --disable-verification flash vbmeta_system (Join-Path $imgDir 'vbmeta_system.img')",
        "& $fb reboot fastboot",
        "Write-Host '=== Flashing Dynamic Partitions (Fastbootd) ==='",
        *[f"& $fb delete-logical-partition {p}_a; & $fb create-logical-partition {p}_a 4096; & $fb flash {p}_a (Join-Path $imgDir '{p}.img')" for p in FASTBOOTD_PARTITIONS],
        "Write-Host 'Done! Format data if clean-flashing, then run: fastboot reboot'",
    ]
    (out_dir / "flash_windows.ps1").write_text("\n".join(ps_script) + "\n", encoding="utf-8")

    if args.dsu_zip:
        import zipfile
        dsu_out = Path(args.dsu_zip).resolve()
        dsu_out.parent.mkdir(parents=True, exist_ok=True)
        dsu_imgs = stage / "dsu_images"
        dsu_imgs.mkdir(parents=True, exist_ok=True)
        print("\n[DSU] Merging mi_ext overlays into system/system_ext/product for gsid compatibility...")
        mi_dir = donor_unpack / "mi_ext"
        if mi_dir.exists():
            def merge_no_clobber(src_dir: Path, dst_dir: Path) -> None:
                if not src_dir.exists():
                    return
                for r, _, files in os.walk(src_dir):
                    rel = Path(r).relative_to(src_dir)
                    tdir = dst_dir / rel
                    tdir.mkdir(parents=True, exist_ok=True)
                    for fn in files:
                        tp = tdir / fn
                        if not tp.exists():
                            shutil.copy2(Path(r) / fn, tp)
            merge_no_clobber(mi_dir / "product", donor_unpack / "product")
            merge_no_clobber(mi_dir / "system_ext", donor_unpack / "system_ext")
            merge_no_clobber(mi_dir / "system", donor_unpack / "system" / "system")
            mi_prop = mi_dir / "etc" / "build.prop"
            prod_prop = donor_unpack / "product" / "etc" / "build.prop"
            if mi_prop.exists() and prod_prop.exists():
                existing_keys = {ln.split("=", 1)[0] for ln in prod_prop.read_text(encoding="utf-8", errors="ignore").splitlines() if "=" in ln}
                extra_lines = [ln for ln in mi_prop.read_text(encoding="utf-8", errors="ignore").splitlines() if "=" in ln and not ln.startswith("#") and ln.split("=", 1)[0] not in existing_keys]
                if extra_lines:
                    with prod_prop.open("a", encoding="utf-8", newline="\n") as f:
                        f.write("\n# Merged from mi_ext for DSU\n" + "\n".join(extra_lines) + "\n")
        for p in ("system", "system_ext", "product"):
            fs_cfg, fc_ctx = reconcile_erofs_configs(p, donor_unpack)
            uuid = "40803400-0000-0000-0000-000000000000" if p == "product" else "40800000-0000-0000-0000-000000000000"
            run_cmd([
                str(MKFS_EROFS),
                "-zlz4hc", "-b", "4096",
                "-T", epoch,
                "-U", uuid,
                f"--fs-config-file={to_cygpath(fs_cfg)}",
                f"--file-contexts={to_cygpath(fc_ctx)}",
                to_cygpath(dsu_imgs / f"{p}.img"),
                to_cygpath(donor_unpack / p),
            ])
        print(f"  [DSU] Packing {dsu_out}...")
        with zipfile.ZipFile(dsu_out, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as zf:
            for p in ("system", "system_ext", "product"):
                zf.write(dsu_imgs / f"{p}.img", arcname=f"{p}.img")
        print(f"  [DSU] Wrote {dsu_out} ({dsu_out.stat().st_size // (1024*1024)} MB)")

    shutil.rmtree(stage, ignore_errors=True)
    print(f"\n[SUCCESS] Finished pipa port written to: {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
