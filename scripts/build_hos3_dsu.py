import re
import shutil
import sys
import time
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

sys.path.insert(0, r"c:\Users\Imtiaz\Desktop\Projetcs\Port Analysis Pipa\scripts")
import port_pipa as pp

ROOT = pp.ROOT
WORK = ROOT / "work" / "hos3_pcmode"
SRC_DSU = ROOT / "work" / "output_port" / "pipa_OS3.0.306_dsu.zip"
OUT_ZIP = WORK / "pipa_OS3.0.306_fixed_dsu.zip"
DSU_IMGS = WORK / "dsu_imgs"
STAGE = WORK / "product_stage"
SYS_STAGE = WORK / "system_stage"
FSCK = ROOT / "tools" / "erofs" / "fsck.erofs.exe"


def run_erofs(cmd):
    for attempt in range(4):
        try:
            pp.run_cmd(cmd, cwd=ROOT)
            return
        except RuntimeError as e:
            if "3221225794" in str(e) and attempt < 3:
                time.sleep(1.5)
                continue
            raise


def patch_device_features_xml(xml_path: Path) -> None:
    """Fix trailing tags outside </features> and unlock supported Game/Video sidebar flags."""
    if not xml_path.is_file():
        return
    txt = xml_path.read_text(encoding="utf-8", errors="replace")
    # Fix stray booleans that were appended after </features>
    txt = re.sub(r'</features>\s*(?:<bool\b[^>]*>[^<]*</bool>\s*)+$', '</features>\n', txt.strip())
    unlock_bools = {
        "support_dolby": "true",
        "support_bt_dolby": "true",
        "support_displayfeature_gamemode_HDR": "true",
        "support_wild_boost_bat_perf": "true",
        "support_game_dim": "true",
        "support_game_app_arrange_function": "true",
        "support_video_dfps": "true",
        "support_videobox_cinema_adapt_ce": "true",
        "support_wifi_boost": "true",
        "support_dual_wifi": "true",
    }
    for name, val in unlock_bools.items():
        pat = re.compile(rf'<bool\s+name="{re.escape(name)}"\s*>[^<]*</bool>')
        repl = f'<bool name="{name}">{val}</bool>'
        if pat.search(txt):
            txt = pat.sub(repl, txt)
        else:
            txt = txt.replace("</features>", f"    {repl}\n</features>")
    ET.fromstring(txt)  # Validate well-formed XML before saving
    xml_path.write_text(txt, encoding="utf-8", newline="\n")


def patch_product_props(prop_path: Path) -> None:
    """Append/update SELinux-allowed product props for Video Toolbox features."""
    if not prop_path.is_file():
        return
    overrides = {
        "debug.config.media.video.aie.support": "true",
        "debug.config.media.video.meeting.support": "true",
        "persist.sys.translate.state.supportAiSubtitles": "true",
        "persist.sys.smartop.support_ysre": "true",
    }
    lines = prop_path.read_text(encoding="utf-8", errors="replace").splitlines()
    seen = set()
    out = []
    for ln in lines:
        key = ln.split("=", 1)[0] if "=" in ln else ""
        if key in overrides:
            if key not in seen:
                out.append(f"{key}={overrides[key]}")
                seen.add(key)
        else:
            out.append(ln)
    for k, v in overrides.items():
        if k not in seen:
            out.append(f"{k}={v}")
    prop_path.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")


def main():
    free_gb = shutil.disk_usage(ROOT).free / (1024**3)
    print(f"Free disk space: {free_gb:.1f} GB")
    if free_gb < 14:
        raise RuntimeError(f"Low disk space ({free_gb:.1f} GB); need >= 14 GB")

    for d in (DSU_IMGS, STAGE, SYS_STAGE):
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True, exist_ok=True)

    print(f"[1/6] Extracting system, system_ext, product images from {SRC_DSU}...")
    with zipfile.ZipFile(SRC_DSU, "r") as zf:
        for img in ("system.img", "system_ext.img", "product.img"):
            zf.extract(img, DSU_IMGS)
            print(f"  extracted {img} ({(DSU_IMGS / img).stat().st_size} B)")

    epoch = str(int(time.time()))

    # Patch system.img (services.jar: SELinuxMMAC + PermissionManagerServiceImpl + AdbService defaults)
    sys_img = DSU_IMGS / "system.img"
    svc_jar = WORK / "out" / "services.jar"
    if svc_jar.is_file():
        print(f"[2/6] Unpacking EROFS system.img -> {SYS_STAGE} & installing patched services.jar...")
        run_erofs([
            str(pp.EXTRACT_EROFS),
            "-i", pp.to_cygpath(sys_img),
            "-x",
            "-o", pp.to_cygpath(SYS_STAGE),
        ])
        fw_dir = SYS_STAGE / "system" / "system" / "framework"
        shutil.copy2(svc_jar, fw_dir / "services.jar")
        (fw_dir / "services.jar.fsv_meta").unlink(missing_ok=True)
        oat64 = fw_dir / "oat" / "arm64"
        for stale in ("services.art", "services.art.fsv_meta", "services.odex", "services.odex.fsv_meta", "services.vdex", "services.vdex.fsv_meta"):
            (oat64 / stale).unlink(missing_ok=True)
        s_fs_cfg, s_fc_ctx = pp.reconcile_erofs_configs("system", SYS_STAGE)
        sys_img.unlink()
        run_erofs([
            str(pp.MKFS_EROFS),
            "-zlz4hc", "-b", "4096",
            "-T", epoch,
            "-U", "40800000-0000-0000-0000-000000000000",
            f"--fs-config-file={pp.to_cygpath(s_fs_cfg)}",
            f"--file-contexts={pp.to_cygpath(s_fc_ctx)}",
            pp.to_cygpath(sys_img),
            pp.to_cygpath(SYS_STAGE / "system"),
        ])
        run_erofs([str(FSCK), pp.to_cygpath(sys_img)])

    prod_img = DSU_IMGS / "product.img"
    print(f"[3/6] Unpacking EROFS product.img -> {STAGE}...")
    run_erofs([
        str(pp.EXTRACT_EROFS),
        "-i", pp.to_cygpath(prod_img),
        "-x",
        "-o", pp.to_cygpath(STAGE),
    ])

    print("[4/6] Installing PipaCustomisation, PipaSecCenterOverlay, MIUIThemeManagerGlobal, KernelSU-Next, and Game/Video sidebar unlocks...")
    prod_root = STAGE / "product"
    patch_device_features_xml(prod_root / "etc" / "device_features" / "pipa.xml")
    patch_product_props(prod_root / "etc" / "build.prop")
    shutil.rmtree(prod_root / "priv-app" / "ZuiTaskbar", ignore_errors=True)
    (prod_root / "etc" / "security" / "adb_keys").unlink(missing_ok=True)
    perm_dir = prod_root / "etc" / "permissions"
    perm_dir.mkdir(parents=True, exist_ok=True)
    (perm_dir / "privapp-permissions-zuitaskbar.xml").unlink(missing_ok=True)
    def_perm_dir = prod_root / "etc" / "default-permissions"
    if def_perm_dir.is_dir():
        (def_perm_dir / "default-permissions-zuitaskbar.xml").unlink(missing_ok=True)

    # Install PipaSecCenterOverlay (hides non-functional GameBird pill in Game Turbo sidebar)
    sc_rro = WORK / "out" / "PipaSecCenterOverlay.apk"
    if not sc_rro.is_file():
        sc_rro = ROOT / "work" / "extras" / "PipaSecCenterOverlay.apk"
    if sc_rro.is_file():
        ov_dir = prod_root / "overlay"
        ov_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(sc_rro, ov_dir / "PipaSecCenterOverlay.apk")

    # Replace classic KernelSU with KernelSU-Next manager APK in product/data-app
    ksun_apk = ROOT / "work" / "extras" / "KernelSU_Next_v3.4.2_33355-release.apk"
    if not ksun_apk.is_file():
        ksun_apk = ROOT / "work" / "extras" / "KernelSU.apk"
    if ksun_apk.is_file():
        for bucket in ("app", "priv-app", "data-app"):
            shutil.rmtree(prod_root / bucket / "KernelSU", ignore_errors=True)
        ksu_dir = prod_root / "data-app" / "KernelSU"
        ksu_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ksun_apk, ksu_dir / "KernelSU.apk")

    pc_dir = prod_root / "priv-app" / "PipaCustomisation"
    pc_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(WORK / "out" / "PipaCustomisation.apk", pc_dir / "PipaCustomisation.apk")
    shutil.rmtree(pc_dir / "oat", ignore_errors=True)

    # Replace MIUIThemeManagerGlobal in priv-app (restored sharedUserId=android.uid.theme, paired with services.jar SELinuxMMAC)
    tm_apk = WORK / "out" / "MIUIThemeManagerGlobal.apk"
    if tm_apk.is_file():
        old_tm = prod_root / "app" / "MIUIThemeManagerGlobal"
        shutil.rmtree(old_tm, ignore_errors=True)
        tm_dir = prod_root / "priv-app" / "MIUIThemeManagerGlobal"
        tm_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(tm_apk, tm_dir / "MIUIThemeManagerGlobal.apk")
        shutil.rmtree(tm_dir / "oat", ignore_errors=True)
        (perm_dir / "privapp-permissions-thememanager.xml").write_text(
            '<?xml version="1.0" encoding="utf-8"?>\n'
            '<permissions>\n'
            '    <privapp-permissions package="com.android.thememanager">\n'
            '        <permission name="android.permission.ACCESS_CACHE_FILESYSTEM" />\n'
            '        <permission name="android.permission.ACCESS_MTP" />\n'
            '        <permission name="android.permission.BIND_WALLPAPER" />\n'
            '        <permission name="android.permission.CHANGE_CONFIGURATION" />\n'
            '        <permission name="android.permission.INTERACT_ACROSS_USERS" />\n'
            '        <permission name="android.permission.MANAGE_USERS" />\n'
            '        <permission name="android.permission.READ_PRIVILEGED_PHONE_STATE" />\n'
            '        <permission name="android.permission.READ_WALLPAPER_INTERNAL" />\n'
            '        <permission name="android.permission.REBOOT" />\n'
            '        <permission name="android.permission.SET_WALLPAPER_COMPONENT" />\n'
            '        <permission name="android.permission.WRITE_MEDIA_STORAGE" />\n'
            '        <permission name="android.permission.WRITE_SECURE_SETTINGS" />\n'
            '    </privapp-permissions>\n'
            '</permissions>\n',
            encoding="utf-8",
        )

    print("[5/6] Reconciling product fs_config/file_contexts & repacking product.img...")
    fs_cfg, fc_ctx = pp.reconcile_erofs_configs("product", STAGE)
    prod_img.unlink()
    run_erofs([
        str(pp.MKFS_EROFS),
        "-zlz4hc", "-b", "4096",
        "-T", epoch,
        "-U", "40803400-0000-0000-0000-000000000000",
        f"--fs-config-file={pp.to_cygpath(fs_cfg)}",
        f"--file-contexts={pp.to_cygpath(fc_ctx)}",
        pp.to_cygpath(prod_img),
        pp.to_cygpath(prod_root),
    ])
    run_erofs([str(FSCK), pp.to_cygpath(prod_img)])

    print(f"[6/6] Packing DSU ZIP -> {OUT_ZIP}...")
    if OUT_ZIP.exists():
        OUT_ZIP.unlink()
    with zipfile.ZipFile(OUT_ZIP, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as zf:
        for img in ("system.img", "system_ext.img", "product.img"):
            zf.write(DSU_IMGS / img, arcname=img)
    print(f"DONE: {OUT_ZIP} ({OUT_ZIP.stat().st_size} B)")
    shutil.rmtree(STAGE, ignore_errors=True)
    shutil.rmtree(SYS_STAGE, ignore_errors=True)
    shutil.rmtree(DSU_IMGS, ignore_errors=True)


if __name__ == "__main__":
    main()
