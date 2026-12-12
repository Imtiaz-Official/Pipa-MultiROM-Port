#!/usr/bin/env python3
"""Build a Xiaomi Pad 6 (pipa) EROFS + KernelSU-Next port from Lenovo TB320FC ZUI 17.0."""

import argparse
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
MKFS_EROFS = TOOLS / "erofs" / "mkfs.erofs.exe"
FSCK_EROFS = TOOLS / "erofs" / "fsck.erofs.exe"
EXTRACT_EROFS = TOOLS / "erofs" / "extract.erofs.exe"

FASTBOOT_PARTITIONS = [
    "abl", "aop", "bluetooth", "boot", "cmnlib", "cmnlib64", "devcfg",
    "dsp", "dtbo", "featenabler", "hyp", "imagefv", "keymaster", "modem",
    "qupfw", "tz", "uefisecapp", "vbmeta", "vbmeta_system", "vendor_boot",
    "xbl", "xbl_config",
]
FASTBOOTD_PARTITIONS = ["vendor", "odm", "system", "system_ext", "product", "mi_ext"]


def to_cygpath(p: Path) -> str:
    return os.path.relpath(p.resolve(), ROOT.resolve()).replace("\\", "/")


def run_cmd(cmd: list[str]) -> None:
    print("  >", " ".join(str(c) for c in cmd))
    for attempt in range(2):
        res = subprocess.run([str(c) for c in cmd], cwd=str(ROOT))
        if res.returncode == 0:
            return
        if res.returncode == 3221225794 and attempt == 0:
            time.sleep(1)
            continue
        raise RuntimeError(f"Command failed ({res.returncode}): {cmd}")


def enforce_vbmeta_disable_flags(vbmeta_path: Path) -> None:
    data = bytearray(vbmeta_path.read_bytes())
    assert data[:4] == b"AVB0", f"Invalid AVB0 header in {vbmeta_path}"
    data[120:124] = b"\x00\x00\x00\x03"
    vbmeta_path.write_bytes(bytes(data))


def set_prop(lines: list[str], key: str, value: str) -> list[str]:
    prefix = f"{key}="
    replaced = False
    out = []
    for line in lines:
        if line.startswith(prefix):
            if not replaced:
                out.append(f"{key}={value}")
                replaced = True
        else:
            out.append(line)
    if not replaced:
        out.append(f"{key}={value}")
    return out


def patch_zui_build_prop(prop_path: Path, part: str, debug_adb: bool = False) -> None:
    if not prop_path.exists():
        return
    lines = prop_path.read_text(encoding="utf-8", errors="ignore").splitlines()
    lines = set_prop(lines, "ro.product.property_source_order", "odm,vendor,product,system_ext,system")
    lines = set_prop(lines, "ro.product.build.16k_page.enabled", "false")
    lines = set_prop(lines, "ro.product.page_size", "4096")
    lines = set_prop(lines, "ro.product.cpu.pagesize.max", "4096")
    if debug_adb and part in ("system", "product"):
        lines = set_prop(lines, "ro.adb.secure", "0")
        lines = set_prop(lines, "persist.sys.usb.config", "adb")
        lines = set_prop(lines, "persist.vendor.usb.config", "adb")
        lines = set_prop(lines, "persist.sys.zui.dis_adb_auth", "true")
        lines = set_prop(lines, "persist.vendor.lgsi.adbdebug", "true")
    if part == "product":
        lines = set_prop(
            lines,
            "ro.product.build.fingerprint",
            "Xiaomi/pipa/miproduct:15/AQ3A.240812.002/ZUI_17.0.356_260601_ROW:user/release-keys",
        )
        lines = set_prop(lines, "vendor.zram.disable", "0")
        lines = set_prop(lines, "ro.vendor.audio.surround.headphone.only", "false")
        lines = set_prop(lines, "ro.config.lgsi.default_refreshrate", "144")
        lines = set_prop(lines, "ro.config.lgsi.surface_flinger.available_refreshrates", "30_60_90_120_144")
        lines = set_prop(lines, "persist.sys.dfps.level", "144")
        lines = set_prop(lines, "persist.vendor.dfps.level", "144")
        lines = set_prop(lines, "ro.surface_flinger.use_content_detection_for_refresh_rate", "true")
        lines = set_prop(lines, "persist.sys.smartpower.limit.max.refresh.rate", "144")
    prop_path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def esc_fc(p: str) -> str:
    return re.sub(r"([.^$*+?{}\[\]\\|()])", r"\\\1", p)


def reconcile_configs(part: str, donor_root: Path, cfg_dir: Path) -> tuple[Path, Path]:
    part_root = donor_root / part
    fs_cfg = cfg_dir / f"{part}_fs_config"
    fc_cfg = cfg_dir / f"{part}_file_contexts"

    fs_map: dict[str, str] = {}
    for line in fs_cfg.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rel = line.split()[0]
            fs_map[rel] = line

    fc_lines = [l for l in fc_cfg.read_text(encoding="utf-8").splitlines() if l.strip()]
    fc_seen = {l.split()[0] for l in fc_lines}

    # Drop entries no longer present on disk
    valid_fs = {}
    for rel, line in fs_map.items():
        if rel == "/" or (part_root / rel.lstrip("/")).exists():
            valid_fs[rel] = line

    valid_fs.setdefault("/", "/ 0 0 0755")
    if "/" not in fc_seen:
        fc_lines.insert(0, "/ u:object_r:system_file:s0")
        fc_seen.add("/")

    for cur_root, dirs, files in os.walk(part_root):
        rel_dir = Path(cur_root).relative_to(part_root)
        for d in dirs:
            rel_p = "/" + (rel_dir / d if str(rel_dir) != "." else Path(d)).as_posix()
            if rel_p not in valid_fs:
                valid_fs[rel_p] = f"{rel_p} 0 0 0755"
            esc = esc_fc(rel_p)
            if esc not in fc_seen:
                fc_lines.append(f"{esc} u:object_r:system_file:s0")
                fc_seen.add(esc)
        for fn in files:
            fp = Path(cur_root) / fn
            rel_p = "/" + (rel_dir / fn if str(rel_dir) != "." else Path(fn)).as_posix()
            if rel_p not in valid_fs:
                is_bin = "/bin/" in rel_p or "/xbin/" in rel_p or rel_p.endswith(".sh")
                valid_fs[rel_p] = f"{rel_p} 0 2000 0755" if is_bin else f"{rel_p} 0 0 0644"
            esc = esc_fc(rel_p)
            if esc not in fc_seen:
                ctx = "u:object_r:system_file:s0"
                if ("/lib/" in rel_p or "/lib64/" in rel_p) and rel_p.endswith(".so"):
                    ctx = "u:object_r:system_lib_file:s0"
                fc_lines.append(f"{esc} {ctx}")
                fc_seen.add(esc)

    out_fs = cfg_dir / f"{part}_fs_config.reconciled"
    out_fc = cfg_dir / f"{part}_file_contexts.reconciled"
    out_fs.write_text("\n".join(sorted(valid_fs.values(), key=lambda s: s.split()[0])) + "\n", encoding="utf-8", newline="\n")
    out_fc.write_text("\n".join(fc_lines) + "\n", encoding="utf-8", newline="\n")
    return out_fs, out_fc


def build_stub_mi_ext(stage_root: Path, out_img: Path, epoch: str) -> None:
    mi_dir = stage_root / "mi_ext_stub"
    shutil.rmtree(mi_dir, ignore_errors=True)
    (mi_dir / "etc").mkdir(parents=True, exist_ok=True)
    (mi_dir / "etc" / "build.prop").write_text("# Clean empty mi_ext stub for pipa ZUI 17\n", encoding="utf-8", newline="\n")
    fs_p = stage_root / "mi_ext_fs_config"
    fc_p = stage_root / "mi_ext_file_contexts"
    fs_p.write_text("/ 0 0 0755\n/etc 0 0 0755\n/etc/build.prop 0 0 0644\n", encoding="utf-8", newline="\n")
    fc_p.write_text("/ u:object_r:system_file:s0\n/etc u:object_r:system_file:s0\n/etc/build\\.prop u:object_r:system_file:s0\n", encoding="utf-8", newline="\n")
    run_cmd([
        str(MKFS_EROFS), "-zlz4hc", "-b", "4096", "-T", epoch,
        "-U", "40800000-0000-0000-0000-000000000000",
        f"--fs-config-file={to_cygpath(fs_p)}",
        f"--file-contexts={to_cygpath(fc_p)}",
        to_cygpath(out_img),
        to_cygpath(mi_dir),
    ])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=str(ROOT / "hos3pad6" / "images"))
    ap.add_argument("--stage", default=str(ROOT / "work" / "zui17_stage"))
    ap.add_argument("--extras", default=str(ROOT / "work" / "extras_zui17"))
    ap.add_argument("--out", default=str(ROOT / "work" / "output_port_zui17"))
    ap.add_argument("--dsu-zip", required=True)
    ap.add_argument("--debug-adb", action="store_true", help="Enable early boot insecure ADB + authorized host key for DSU diagnostics")
    args = ap.parse_args()

    base_dir = Path(args.base).resolve()
    stage = Path(args.stage).resolve()
    donor = stage / "donor"
    cfg_dir = stage / "config"
    extras = Path(args.extras).resolve()
    out_dir = Path(args.out).resolve()
    out_imgs = out_dir / "images"
    out_imgs.mkdir(parents=True, exist_ok=True)

    print("[1/4] Copying untouched pipa firmware, KernelSU-Next boot, vendor, odm, and patched vbmeta*...")
    for p in FASTBOOT_PARTITIONS + ["vendor", "odm"]:
        shutil.copy2(base_dir / f"{p}.img", out_imgs / f"{p}.img")
    enforce_vbmeta_disable_flags(out_imgs / "vbmeta.img")
    enforce_vbmeta_disable_flags(out_imgs / "vbmeta_system.img")

    print("[2/4] Applying pipa hardware transplants, APKs, debloat, framework & services patches...")
    prod = donor / "product"
    sext = donor / "system_ext"
    sys_root = donor / "system" / "system"

    # Extract displayconfig from hos3pad6 base (ZUI 17 already carries VNDK v30..v33)
    base_tmp = stage / "_base_extract"
    shutil.rmtree(base_tmp, ignore_errors=True)
    base_tmp.mkdir(parents=True)
    run_cmd([str(EXTRACT_EROFS), "-i", to_cygpath(base_dir / "product.img"), "-X", "/etc/displayconfig", "-r", "-f", "-s", "-o", to_cygpath(base_tmp)])
    dc_dst = prod / "etc" / "displayconfig"
    shutil.rmtree(dc_dst, ignore_errors=True)
    shutil.copytree(base_tmp / "product" / "etc" / "displayconfig", dc_dst)
    (sext / "apex" / "com.android.vndk.v34.apex").unlink(missing_ok=True)
    shutil.rmtree(base_tmp, ignore_errors=True)

    # Custom hardware RRO + PipaCustomisation + KernelSU (in product/app for AOSP/ZUI) + MiuiCamera + privapp permissions
    (prod / "overlay").mkdir(parents=True, exist_ok=True)
    shutil.copy2(extras / "PipaZuiHardwareOverlay.apk", prod / "overlay" / "PipaZuiHardwareOverlay.apk")

    shutil.rmtree(prod / "data-app", ignore_errors=True)
    ksu_dst = prod / "app" / "KernelSU"
    ksu_dst.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "work" / "extras" / "KernelSU.apk", ksu_dst / "KernelSU.apk")

    pc_dst = prod / "priv-app" / "PipaCustomisation"
    pc_dst.mkdir(parents=True, exist_ok=True)
    shutil.copy2(extras / "PipaCustomisation.apk", pc_dst / "PipaCustomisation.apk")

    cam_dst = prod / "priv-app" / "MiuiCamera"
    shutil.rmtree(cam_dst, ignore_errors=True)
    cam_dst.mkdir(parents=True, exist_ok=True)
    shutil.copy2(extras / "MiuiCamera.apk", cam_dst / "MiuiCamera.apk")

    cam_lib_src = extras / "system_ext_lib64"
    if cam_lib_src.is_dir():
        sext_lib64 = sext / "lib64"
        sext_lib64.mkdir(parents=True, exist_ok=True)
        pub_libs = []
        for so in sorted(cam_lib_src.glob("*.so")):
            shutil.copy2(so, sext_lib64 / so.name)
            pub_libs.append(so.name)
        if pub_libs:
            (sext / "etc").mkdir(parents=True, exist_ok=True)
            (sext / "etc" / "public.libraries-miuicamera.txt").write_text("\n".join(pub_libs) + "\n", encoding="utf-8", newline="\n")

    perm_dst = prod / "etc" / "permissions"
    perm_dst.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "src" / "PipaCustomisation" / "privapp-permissions-pipa.xml", perm_dst / "privapp-permissions-pipa.xml")
    shutil.copy2(extras / "privapp-permissions-com.android.camera.xml", perm_dst / "privapp-permissions-com.android.camera.xml")
    dsu_miext_perm = extras / "privapp-permissions-dsu-miext.xml"
    if dsu_miext_perm.is_file():
        shutil.copy2(dsu_miext_perm, perm_dst / "privapp-permissions-dsu-miext.xml")

    # User-chosen Google media/office debloat
    for app_name in ("Chrome", "Drive", "Gmail2", "Maps", "Meet", "Photos", "Videos", "YouTube", "YTMusic"):
        target_app = prod / "app" / app_name
        if target_app.exists():
            shutil.rmtree(target_app)
            print("  [Debloat] Removed:", target_app.relative_to(donor))

    # Install patched framework.jar & services.jar + clean stale ART/oat artifacts
    fw_dir = sys_root / "framework"
    shutil.copy2(extras / "framework.jar", fw_dir / "framework.jar")
    (fw_dir / "framework.jar.fsv_meta").unlink(missing_ok=True)
    for bf in list(fw_dir.glob("boot-framework.*")) + list((fw_dir / "arm").glob("boot-framework.*")) + list((fw_dir / "arm64").glob("boot-framework.*")):
        bf.unlink(missing_ok=True)

    shutil.copy2(extras / "services.jar", fw_dir / "services.jar")
    for meta in ("services.jar.fsv_meta", "services.jar.prof", "services.jar.bprof"):
        (fw_dir / meta).unlink(missing_ok=True)
    oat64 = fw_dir / "oat" / "arm64"
    for stale in ("services.art", "services.art.fsv_meta", "services.odex", "services.odex.fsv_meta", "services.vdex", "services.vdex.fsv_meta"):
        (oat64 / stale).unlink(missing_ok=True)

    # Patch build.props
    patch_zui_build_prop(sys_root / "build.prop", "system", debug_adb=args.debug_adb)
    patch_zui_build_prop(sext / "etc" / "build.prop", "system_ext", debug_adb=args.debug_adb)
    patch_zui_build_prop(prod / "etc" / "build.prop", "product", debug_adb=args.debug_adb)

    adb_rc = prod / "etc" / "init" / "pipa_debug_adb.rc"
    adb_key_sys = sys_root / "etc" / "security" / "adb_keys"
    adb_key_prod = prod / "etc" / "security" / "adb_keys"
    if args.debug_adb:
        adb_rc.parent.mkdir(parents=True, exist_ok=True)
        adb_rc.write_text(
            "on post-fs-data\n"
            "    setprop persist.vendor.usb.config adb\n"
            "    setprop persist.sys.usb.config adb\n"
            "    setprop persist.sys.zui.dis_adb_auth true\n\n"
            "on boot\n"
            "    setprop sys.usb.configfs 1\n"
            "    setprop sys.usb.config adb\n"
            "    start adbd\n\n"
            "on property:sys.usb.config=none\n"
            "    setprop sys.usb.config adb\n",
            encoding="utf-8",
            newline="\n",
        )
        host_key = Path.home() / ".android" / "adbkey.pub"
        if host_key.is_file():
            adb_key_sys.parent.mkdir(parents=True, exist_ok=True)
            adb_key_prod.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(host_key, adb_key_sys)
            shutil.copy2(host_key, adb_key_prod)
        print("  [Debug] Enabled early-boot insecure ADB + host adb_keys")
    else:
        adb_rc.unlink(missing_ok=True)
        adb_key_sys.unlink(missing_ok=True)
        adb_key_prod.unlink(missing_ok=True)

    print("[3/4] Reconciling configs and building EROFS images...")
    epoch = str(int(time.time()))
    for p in ("system", "system_ext", "product"):
        fs_cfg, fc_ctx = reconcile_configs(p, donor, cfg_dir)
        uuid = "40803400-0000-0000-0000-000000000000" if p == "product" else "40800000-0000-0000-0000-000000000000"
        run_cmd([
            str(MKFS_EROFS), "-zlz4hc", "-b", "4096", "-T", epoch, "-U", uuid,
            f"--fs-config-file={to_cygpath(fs_cfg)}",
            f"--file-contexts={to_cygpath(fc_ctx)}",
            to_cygpath(out_imgs / f"{p}.img"),
            to_cygpath(donor / p),
        ])
        run_cmd([str(FSCK_EROFS), to_cygpath(out_imgs / f"{p}.img")])

    build_stub_mi_ext(stage, out_imgs / "mi_ext.img", epoch)
    run_cmd([str(FSCK_EROFS), to_cygpath(out_imgs / "mi_ext.img")])

    print("[4/4] Writing manifests, flash_windows.ps1, and Zip64 DSU ZIP...")
    (out_dir / "flashall_fastboot.txt").write_text("\n".join(["codename:pipa", *FASTBOOT_PARTITIONS]), encoding="utf-8", newline="\r\n")
    (out_dir / "flashall_fastbootd.txt").write_text("\n".join(["codename:pipa", *FASTBOOTD_PARTITIONS]), encoding="utf-8", newline="\r\n")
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

    dsu_out = Path(args.dsu_zip).resolve()
    dsu_out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dsu_out, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as zout:
        for p in ("system", "system_ext", "product"):
            img_p = out_imgs / f"{p}.img"
            with open(img_p, "rb") as src, zout.open(f"{p}.img", "w", force_zip64=True) as dst:
                shutil.copyfileobj(src, dst, 4 * 1024 * 1024)
    print(f"[SUCCESS] ZUI 17 pipa port ready: {out_dir}")
    print(f"          DSU ZIP: {dsu_out} ({dsu_out.stat().st_size} B)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
