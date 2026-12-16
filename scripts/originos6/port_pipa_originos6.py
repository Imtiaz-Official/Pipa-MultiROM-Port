#!/usr/bin/env python3
"""Build a Xiaomi Pad 6 (pipa) EROFS + KernelSU-Next port from vivo Pad3 OriginOS 6 (DPD2345)."""

import argparse
import os
import re
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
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


def run_cmd(cmd: list[str], cwd: Path | None = None) -> None:
    print("  >", " ".join(str(c) for c in cmd))
    for attempt in range(2):
        res = subprocess.run([str(c) for c in cmd], cwd=str(cwd or ROOT))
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


def patch_origin_build_prop(prop_path: Path, part: str, debug_adb: bool = False) -> None:
    if not prop_path.exists():
        return
    lines = prop_path.read_text(encoding="utf-8", errors="ignore").splitlines()
    lines = set_prop(lines, "ro.product.property_source_order", "product,system,system_ext,vendor,odm")
    lines = set_prop(lines, "ro.product.build.16k_page.enabled", "false")
    lines = set_prop(lines, "ro.product.page_size", "4096")
    lines = set_prop(lines, "ro.product.cpu.pagesize.max", "4096")
    lines = set_prop(lines, "ro.control_privapp_permissions", "log")
    if part in ("system", "product"):
        lines = set_prop(lines, "ro.product.locale", "en-US")
        lines = set_prop(lines, "ro.product.locale.language", "en")
        lines = set_prop(lines, "ro.product.locale.region", "US")
        lines = set_prop(lines, "persist.sys.locale", "en-US")
    if part == "system":
        lines = set_prop(lines, "ro.vivo.dyn.support", "no")
        lines = set_prop(lines, "ro.vivo.cota.enable", "0")
        lines = set_prop(lines, "ro.sys.vivo.otaPackageEnablePostinstall", "false")
        lines = set_prop(lines, "ro.sys.vivo.otaEnablePostinstall", "false")
        lines = set_prop(lines, "ro.vendor.display.default_fps", "144")
        lines = set_prop(lines, "ro.vendor.fps.switch.default", "false")
        lines = set_prop(lines, "ro.surface_flinger.set_touch_timer_ms", "4000")
        lines = set_prop(lines, "ro.surface_flinger.set_idle_timer_ms", "4000")
        lines = set_prop(lines, "debug.sf.set_idle_timer_ms", "4000")
        lines = set_prop(lines, "ro.surface_flinger.use_content_detection_for_refresh_rate", "false")
        lines = set_prop(lines, "ro.surface_flinger.game_default_frame_rate_override", "144")
        lines = set_prop(lines, "ro.surface_flinger.enable_frame_rate_override", "false")
        lines = set_prop(lines, "debug.sf.latch_unsignaled", "1")
    if debug_adb and part in ("system", "product"):
        lines = set_prop(lines, "ro.adb.secure", "0")
        lines = set_prop(lines, "persist.sys.usb.config", "mtp,adb")
        lines = set_prop(lines, "persist.vendor.usb.config", "mtp,adb")
        lines = set_prop(lines, "ro.vivo.disable.vusbd", "1")
    elif part in ("system", "product"):
        lines = set_prop(lines, "persist.sys.usb.config", "mtp")
        lines = set_prop(lines, "persist.vendor.usb.config", "mtp")
    if part == "product":
        lines = set_prop(lines, "vendor.zram.disable", "0")
        lines = set_prop(lines, "ro.vendor.audio.surround.headphone.only", "false")
        # Settings gates the refresh-mode list on DisplayUtils.getMaximumFpsSupported()
        # -> SystemProperties.getInt("persist.vivo.phone.fps_max", 60). The vivo donor
        # ships 120, which hides "mode_hundred_forty_four" even though the pipa panel
        # (and SurfaceFlinger) already run 144 Hz.
        lines = set_prop(lines, "persist.vivo.phone.fps_max", "144")
        lines = set_prop(lines, "persist.sys.vivo.face.assistant", "0")
        lines = set_prop(lines, "persist.sys.dfps.level", "144")
        lines = set_prop(lines, "persist.vendor.dfps.level", "144")
        lines = set_prop(lines, "ro.vendor.display.default_fps", "144")
        lines = set_prop(lines, "ro.vendor.fps.switch.default", "false")
        lines = set_prop(lines, "ro.surface_flinger.use_content_detection_for_refresh_rate", "false")
        lines = set_prop(lines, "ro.surface_flinger.set_touch_timer_ms", "4000")
        lines = set_prop(lines, "ro.surface_flinger.set_idle_timer_ms", "4000")
        lines = set_prop(lines, "debug.sf.set_idle_timer_ms", "4000")
        lines = set_prop(lines, "ro.surface_flinger.game_default_frame_rate_override", "144")
        lines = set_prop(lines, "ro.surface_flinger.enable_frame_rate_override", "false")
        lines = set_prop(lines, "debug.sf.latch_unsignaled", "1")
        lines = set_prop(lines, "persist.sys.smartpower.limit.max.refresh.rate", "144")
        lines = set_prop(lines, "ro.vivo.user_refresh_rate_setting", "true")
        lines = set_prop(lines, "debug.sensors.diag_buffer_log", "false")
        lines = set_prop(lines, "persist.vivo.disable.cngms", "no")
        lines = set_prop(lines, "ro.vivo.default.inputmethod", "com.google.android.inputmethod.latin")
    prop_path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def patch_vintf_device_matrix(matrix_path: Path, vendor_extract_root: Path) -> None:
    """Mark any donor device compatibility_matrix HAL missing from pipa vendor/odm as optional='true'."""
    pipa_hals: set[str] = set()
    for sub in ("vendor/etc/vintf", "odm/etc/vintf"):
        vdir = vendor_extract_root / sub
        if not vdir.exists():
            continue
        for root, _, fs in os.walk(vdir):
            for fn in fs:
                if not fn.endswith(".xml"):
                    continue
                try:
                    t = ET.parse(Path(root) / fn)
                    for h in t.findall(".//hal/name"):
                        if h.text:
                            pipa_hals.add(h.text.strip())
                except Exception:
                    pass

    assert len(pipa_hals) > 20, f"Expected pipa vendor HALs in {vendor_extract_root}, got {len(pipa_hals)}"
    tree = ET.parse(matrix_path)
    root_el = tree.getroot()
    marked = 0
    for hal in root_el.findall("./hal"):
        name = hal.findtext("name")
        if name and name.strip() not in pipa_hals:
            if hal.attrib.get("optional") != "true":
                hal.set("optional", "true")
                marked += 1
    tree.write(matrix_path, encoding="utf-8", xml_declaration=True)
    print(f"  [VINTF] Marked {marked} missing donor HALs optional='true' (kept {len(pipa_hals)} pipa HALs strict)")


def find_keytool() -> Path:
    """Locate keytool executable in PATH or standard JDK/Android Studio installs."""
    found = shutil.which("keytool")
    if found:
        return Path(found)
    candidates = [
        *sorted(Path(r"C:\Program Files\Java").glob("jdk*/bin/keytool.exe"), reverse=True),
        Path(r"C:\Program Files\Android\Android Studio\jbr\bin\keytool.exe"),
    ]
    for cand in candidates:
        if cand.is_file():
            return cand
    raise FileNotFoundError("keytool executable not found in PATH or JDK/Android Studio")


def patch_mac_permissions(mac_xml: Path, keystore: Path) -> None:
    """Register pipa_release.jks signer with seinfo=platform in plat_mac_permissions.xml."""
    if not mac_xml.is_file() or not keystore.is_file():
        return
    keytool = find_keytool()
    der = subprocess.check_output([
        str(keytool), "-exportcert",
        "-keystore", str(keystore),
        "-storepass", "pipaport123",
        "-alias", "pipakey",
    ])
    sig_hex = der.hex()
    tree = ET.parse(mac_xml)
    root_el = tree.getroot()
    for signer in root_el.findall("signer"):
        if (signer.get("signature") or "").lower() == sig_hex:
            print(f"  [SELinux] Signer already registered in {mac_xml.name}")
            return
    signer_el = ET.Element("signer", {"signature": sig_hex})
    ET.SubElement(signer_el, "seinfo", {"value": "platform"})
    root_el.insert(0, signer_el)
    tree.write(mac_xml, encoding="iso-8859-1", xml_declaration=True)
    print(f"  [SELinux] Added pipa_release.jks platform signer to {mac_xml.name}")


def patch_bluetooth_property_contexts(prop_ctx: Path) -> None:
    """Map Vivo Bluetooth settable properties to bluetooth_prop so com.android.bluetooth doesn't crash."""
    if not prop_ctx.is_file():
        return
    marker = "# pipa-originos6-bt-props"
    txt = prop_ctx.read_text(encoding="utf-8", errors="ignore")
    if marker in txt:
        print(f"  [SELinux] {prop_ctx.name} already has BT property_contexts rules")
        return
    rules = (
        f"\n{marker}: allow com.android.bluetooth (u:r:bluetooth:s0) to set Vivo BT properties\n"
        "vendor.vivobluetooth.                      u:object_r:bluetooth_prop:s0\n"
        "sys.vivo.bt_                               u:object_r:bluetooth_prop:s0\n"
        "sys.vivo.refine_low_volume_                u:object_r:bluetooth_prop:s0\n"
        "persist.vivo.bluetooth.                    u:object_r:bluetooth_prop:s0\n"
        "persist.vivo.Lea.                          u:object_r:bluetooth_prop:s0\n"
        "persist.sys.audio.vapc.sco.enable          u:object_r:bluetooth_prop:s0\n"
        "persist.sys.bluetooth.btsnooplogmode       u:object_r:bluetooth_prop:s0\n"
    )
    prop_ctx.write_text(txt.rstrip("\n") + "\n" + rules, encoding="utf-8", newline="\n")
    print(f"  [SELinux] Added Vivo BT bluetooth_prop rules to {prop_ctx.name}")


def patch_vivo_init_binary(donor_sys_root: Path) -> None:
    """Bypass vivo SetupSelinux vfcheck() reboot('survival') when ro.boot.veritymode is absent."""
    init_bin = donor_sys_root / "system" / "bin" / "init"
    if not init_bin.is_file():
        return
    data = bytearray(init_bin.read_bytes())
    off = 0x21927C
    orig_sig = bytes.fromhex("e6e60694a0030034")      # bl access@plt ; cbz w0, 0x2192f0
    patched_sig = bytes.fromhex("e6e606941d000014")   # bl access@plt ; b   0x2192f0 (skip VCheckCriticalFiles)
    window = bytes(data[off - 4 : off + 4])
    if window == patched_sig:
        print("  [InitBin] /system/bin/init vfcheck bypass already applied")
        return
    if window != orig_sig:
        raise RuntimeError(
            f"Unexpected /system/bin/init bytes at 0x{off-4:x}: {window.hex()} (expected {orig_sig.hex()})"
        )
    data[off : off + 4] = bytes.fromhex("1d000014")
    init_bin.write_bytes(bytes(data))
    print("  [InitBin] Patched /system/bin/init @ 0x21927c: cbz->b (skip vivo vfcheck reboot survival)")


def patch_init_scripts(donor_sys_root: Path, prod_root: Path, debug_adb: bool) -> None:
    patch_vivo_init_binary(donor_sys_root)
    init_dir = donor_sys_root / "system" / "etc" / "init"
    # Remove unsupported / blocking vivo-only init scripts
    for rc_name in (
        "init.touch.fw.rc",
        "securemount.rc",
        "tango-binfmt.rc",
        "vendor.factory.hardware.vivoatcmd-service.rc",
        "vendor.vivo.hardware.camera.cameralog@1.0-service.rc",
        "vendor.vivo.hardware.nativecamera.provider@1.0-service.rc",
    ):
        rc_p = init_dir / rc_name
        if rc_p.exists():
            rc_p.unlink()
            print(f"  [Init] Removed unsupported {rc_name}")

    # Disable mount_cota / cotamnt trigger in system/etc/init/hw/init.rc (no cota partition on pipa)
    main_rc = init_dir / "hw" / "init.rc"
    if main_rc.exists():
        mtxt = main_rc.read_text(encoding="utf-8", errors="ignore")
        new_mtxt = mtxt.replace("    start cotamnt\n    mount_cota\n", "    # disabled on pipa (no cota partition)\n")
        if new_mtxt != mtxt:
            main_rc.write_text(new_mtxt, encoding="utf-8", newline="\n")
            print("  [Init] Disabled mount_cota in /system/etc/init/hw/init.rc")

    # Avoid netbpfload reboot loop during DSU bring-up when debug_adb is active
    bpf_rc = init_dir / "netbpfload.rc"
    if debug_adb and bpf_rc.exists():
        btxt = bpf_rc.read_text(encoding="utf-8", errors="ignore")
        new_btxt = btxt.replace("    reboot_on_failure reboot,netbpfload-missing\n", "    # debug_adb: reboot_on_failure disabled\n")
        if new_btxt != btxt:
            bpf_rc.write_text(new_btxt, encoding="utf-8", newline="\n")
            print("  [Init] Disabled netbpfload reboot_on_failure for DSU diagnostics")

    # Comment out vivo_check service + diag_mdlog triggers in /init.vivo.rc
    # (vivo_check domain missing from sepolicy; diag_mdlog holds DIAG_WS wakeup source on Wi-Fi pipa)
    vivo_rc = donor_sys_root / "init.vivo.rc"
    if vivo_rc.exists():
        txt = vivo_rc.read_text(encoding="utf-8", errors="ignore")
        patched_txt = re.sub(
            r"on property:vold\.post_fs_data_done=1\s*\n\s*start check_ex_att\s*\n\s*service check_ex_att /system/bin/check_ex_att\.sh\s*\n\s*disabled\s*\n\s*user root\s*\n\s*oneshot\s*\n\s*seclabel u:r:vivo_check:s0",
            "# disabled on pipa (no vivo_check domain)",
            txt,
        )
        patched_txt = re.sub(
            r"# vivo (?:jupengfei|luojiawei) add for diag_mdlog begin[\s\S]*?# vivo (?:jupengfei|luojiawei) add for diag_mdlog end",
            "# diag_mdlog disabled on pipa (prevents DIAG_WS kernel suspend aborts)",
            patched_txt,
        )
        if patched_txt != txt:
            vivo_rc.write_text(patched_txt, encoding="utf-8", newline="\n")
            print("  [Init] Disabled check_ex_att & diag_mdlog triggers in /init.vivo.rc")

    # Early-boot ADB / bypass vivo vusbd & 0x2d95 gadget conflict
    usb_rc = init_dir / "hw" / "init.usb.configfs.rc"
    adb_rc = prod_root / "etc" / "init" / "pipa_debug_adb.rc"
    adb_key_sys = donor_sys_root / "system" / "etc" / "security" / "adb_keys"
    adb_key_prod = prod_root / "etc" / "security" / "adb_keys"

    if usb_rc.exists():
        utxt = usb_rc.read_text(encoding="utf-8", errors="ignore")
        new_utxt = utxt
        if "on property:sys.usb.config=mtp " not in new_utxt:
            rm_f1_f9 = "\n".join(f"    rm /config/usb_gadget/g1/configs/b.1/f{i}" for i in range(1, 10))
            mtp_blocks = (
                "\n# pipa MTP / PTP configfs triggers (vendor.usb.use_ffs_mtp=0 -> mtp.gs0 / ptp.gs1)\n"
                "on property:sys.usb.config=mtp && property:sys.usb.configfs=1\n"
                "    write /config/usb_gadget/g1/configs/b.1/strings/0x409/configuration \"mtp\"\n"
                f"{rm_f1_f9}\n"
                "    symlink /config/usb_gadget/g1/functions/mtp.gs0 /config/usb_gadget/g1/configs/b.1/f1\n"
                "    write /config/usb_gadget/g1/UDC ${sys.usb.controller}\n"
                "    setprop sys.usb.state ${sys.usb.config}\n\n"
                "on property:sys.usb.config=mtp,adb && property:sys.usb.configfs=1\n"
                "    start adbd\n\n"
                "on property:sys.usb.ffs.ready=1 && property:sys.usb.config=mtp,adb && property:sys.usb.configfs=1\n"
                "    write /config/usb_gadget/g1/configs/b.1/strings/0x409/configuration \"mtp_adb\"\n"
                f"{rm_f1_f9}\n"
                "    symlink /config/usb_gadget/g1/functions/mtp.gs0 /config/usb_gadget/g1/configs/b.1/f1\n"
                "    symlink /config/usb_gadget/g1/functions/ffs.adb /config/usb_gadget/g1/configs/b.1/f2\n"
                "    write /config/usb_gadget/g1/UDC ${sys.usb.controller}\n"
                "    setprop sys.usb.state ${sys.usb.config}\n\n"
                "on property:sys.usb.config=ptp && property:sys.usb.configfs=1\n"
                "    write /config/usb_gadget/g1/configs/b.1/strings/0x409/configuration \"ptp\"\n"
                f"{rm_f1_f9}\n"
                "    symlink /config/usb_gadget/g1/functions/ptp.gs1 /config/usb_gadget/g1/configs/b.1/f1\n"
                "    write /config/usb_gadget/g1/UDC ${sys.usb.controller}\n"
                "    setprop sys.usb.state ${sys.usb.config}\n\n"
                "on property:sys.usb.config=ptp,adb && property:sys.usb.configfs=1\n"
                "    start adbd\n\n"
                "on property:sys.usb.ffs.ready=1 && property:sys.usb.config=ptp,adb && property:sys.usb.configfs=1\n"
                "    write /config/usb_gadget/g1/configs/b.1/strings/0x409/configuration \"ptp_adb\"\n"
                f"{rm_f1_f9}\n"
                "    symlink /config/usb_gadget/g1/functions/ptp.gs1 /config/usb_gadget/g1/configs/b.1/f1\n"
                "    symlink /config/usb_gadget/g1/functions/ffs.adb /config/usb_gadget/g1/configs/b.1/f2\n"
                "    write /config/usb_gadget/g1/UDC ${sys.usb.controller}\n"
                "    setprop sys.usb.state ${sys.usb.config}\n"
            )
            new_utxt = new_utxt.rstrip() + "\n" + mtp_blocks
        if debug_adb:
            new_utxt = new_utxt.replace("setprop sys.usb.config vusbd", "setprop sys.usb.config adb")
            new_utxt = re.sub(
                r"on property:sys\.usb\.config=adb && property:sys\.usb\.configfs=1\s*\n\s*write /config/usb_gadget/g1/idVendor 0x2d95\s*\n\s*write /config/usb_gadget/g1/idProduct 0x6001\s*\n",
                "",
                new_utxt,
            )
        if new_utxt != utxt:
            usb_rc.write_text(new_utxt, encoding="utf-8", newline="\n")
            print("  [Init] Patched init.usb.configfs.rc (added mtp/ptp triggers; cleaned adb)")

    if debug_adb:
        adb_rc.parent.mkdir(parents=True, exist_ok=True)
        adb_rc.write_text(
            "on init\n"
            "    setprop ro.adb.secure 0\n"
            "    setprop ro.vivo.disable.vusbd 1\n"
            "    setprop persist.vendor.usb.config mtp,adb\n"
            "    setprop persist.sys.usb.config mtp,adb\n"
            "    mkdir /config/usb_gadget/g1 0770\n"
            "    mkdir /config/usb_gadget/g1/strings/0x409 0770\n"
            "    write /config/usb_gadget/g1/bcdUSB 0x0200\n"
            "    write /config/usb_gadget/g1/idVendor 0x18d1\n"
            "    write /config/usb_gadget/g1/idProduct 0x4ee7\n"
            "    write /config/usb_gadget/g1/strings/0x409/serialnumber ${ro.serialno}\n"
            "    write /config/usb_gadget/g1/strings/0x409/manufacturer Xiaomi\n"
            "    write /config/usb_gadget/g1/strings/0x409/product pipa\n"
            "    mkdir /config/usb_gadget/g1/functions/ffs.adb\n"
            "    mkdir /config/usb_gadget/g1/configs/b.1 0770\n"
            "    mkdir /config/usb_gadget/g1/configs/b.1/strings/0x409 0770\n"
            "    write /config/usb_gadget/g1/configs/b.1/strings/0x409/configuration \"adb\"\n"
            "    mkdir /dev/usb-ffs 0775 shell system\n"
            "    mkdir /dev/usb-ffs/adb 0770 shell system\n"
            "    mount functionfs adb /dev/usb-ffs/adb uid=2000,gid=1000,rmode=0770,fmode=0660\n"
            "    setprop sys.usb.controller a600000.dwc3\n"
            "    setprop sys.usb.configfs 1\n"
            "    setprop sys.usb.config adb\n"
            "    start adbd\n\n"
            "on early-fs\n"
            "    setprop ro.adb.secure 0\n"
            "    setprop ro.vivo.disable.vusbd 1\n"
            "    setprop sys.usb.configfs 1\n"
            "    setprop sys.usb.config adb\n"
            "    start adbd\n\n"
            "on post-fs\n"
            "    setprop persist.vendor.usb.config mtp,adb\n"
            "    setprop persist.sys.usb.config mtp,adb\n"
            "    setprop ro.vivo.disable.vusbd 1\n"
            "    setprop ro.adb.secure 0\n\n"
            "on boot\n"
            "    mkdir /config/usb_gadget/g1/functions/mtp.gs0\n"
            "    setprop sys.usb.configfs 1\n"
            "    setprop sys.usb.config mtp,adb\n"
            "    start adbd\n\n"
            "on property:sys.usb.config=none && property:sys.boot_completed!=1\n"
            "    setprop sys.usb.config adb\n",
            encoding="utf-8",
            newline="\n",
        )
        early_adbd_src = ROOT / "work" / "extras_originos6" / "adbd"
        early_adbd_dst = donor_sys_root / "system" / "bin" / "adbd"
        if early_adbd_src.is_file():
            shutil.copy2(early_adbd_src, early_adbd_dst)
            print("  [Debug] Installed standalone /system/bin/adbd for early-fs ADB")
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

    # pipa display props: unlock 144 Hz.
    # persist.* values shipped in build.prop only act as defaults - any value already
    # stored in /data/property wins on later boots. Enforce the ceiling from init so
    # DisplayUtils.getMaximumFpsSupported() reports 144 and Settings stops hiding
    # "mode_hundred_forty_four" (the vivo donor build.prop pins fps_max=120).
    disp_rc = prod_root / "etc" / "init" / "pipa_display_props.rc"
    disp_rc.parent.mkdir(parents=True, exist_ok=True)
    disp_rc.write_text(
        "on post-fs-data\n"
        "    setprop persist.vivo.phone.fps_max 144\n"
        "    setprop persist.sys.dfps.level 144\n"
        "    setprop persist.vendor.dfps.level 144\n"
        "    setprop persist.sys.smartpower.limit.max.refresh.rate 144\n"
        "    setprop debug.sf.set_idle_timer_ms 4000\n"
        "    setprop debug.sensors.diag_buffer_log false\n"
        "    setprop persist.vivo.disable.cngms no\n\n"
        "on boot\n"
        "    setprop persist.vivo.phone.fps_max 144\n"
        "    setprop persist.sys.dfps.level 144\n"
        "    setprop persist.vendor.dfps.level 144\n"
        "    setprop persist.sys.smartpower.limit.max.refresh.rate 144\n"
        "    setprop debug.sf.set_idle_timer_ms 4000\n"
        "    setprop debug.sensors.diag_buffer_log false\n"
        "    setprop persist.vivo.disable.cngms no\n",
        encoding="utf-8",
        newline="\n",
    )
    print("  [Props] Enforcing persist.vivo.phone.fps_max=144 & persist.vivo.disable.cngms=no via pipa_display_props.rc")


def enable_vivo_face_features(prod_root: Path) -> None:
    """Restore the vivo "Fingerprint, face & password" union biometric tile.

    Vivo's domestic Settings builds a single union tile for face/password and only
    publishes it when BiometricsUtils.isSupportFaceAuth() or isSupportFinger() is
    true (see TileUtils.isUnionFingerOrFaceTileEnable, priority -0xfd2). pipa has
    neither an IR face sensor nor a fingerprint reader, so both checks return false
    and the entry disappears entirely - leaving only the generic "Security" page.

    Declaring the vendor face feature (the one Vivo's own check reads in
    BiometricsUtils.isSupportFaceUnlockRecognition) makes Settings treat the pad as
    a face-capable device, which restores the stock tile placement in front of
    Security without touching the Settings APK.
    """
    perm_dir = prod_root / "etc" / "permissions"
    perm_dir.mkdir(parents=True, exist_ok=True)
    (perm_dir / "pipa_face_feature.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        "<permissions>\n"
        '    <feature name="vendor.vivo.hardware.biometrics.face" />\n'
        '    <feature name="android.hardware.biometrics.face" />\n'
        "</permissions>\n",
        encoding="utf-8",
        newline="\n",
    )
    print("  [Face] Declared vendor.vivo.hardware.biometrics.face + android.hardware.biometrics.face")


def install_pipa_face_service(prod_root: Path, extras: Path) -> None:
    """Install PipaFaceService.apk + arm64 TFLite native libs into /product/priv-app/PipaFaceService."""
    apk_src = extras / "PipaFaceService.apk"
    if not apk_src.is_file():
        print("  [Face] SKIP PipaFaceService.apk (not present in extras)")
        return
    dst_dir = prod_root / "priv-app" / "PipaFaceService"
    lib_dir = dst_dir / "lib" / "arm64"
    if lib_dir.exists():
        shutil.rmtree(lib_dir)
    dst_dir.mkdir(parents=True, exist_ok=True)
    lib_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(apk_src, dst_dir / "PipaFaceService.apk")
    import zipfile as _zf
    with _zf.ZipFile(apk_src, "r") as zf:
        for member in zf.namelist():
            if member.startswith("lib/arm64-v8a/") and member.endswith(".so"):
                so_name = Path(member).name
                with open(lib_dir / so_name, "wb") as out_f:
                    out_f.write(zf.read(member))
    print("  [Face] Installed PipaFaceService.apk + arm64 TFLite libs at /product/priv-app/PipaFaceService")


def install_pipa_dolby(prod_root: Path, extras: Path) -> None:
    """Install upgraded PipaDolby (com.pipa.dolby, Material 3 UI + session-0 engine) + QS tile overlays."""
    # Remove LunarisDolby if previously staged
    shutil.rmtree(prod_root / "priv-app" / "LunarisDolby", ignore_errors=True)
    (prod_root / "etc" / "permissions" / "privapp-permissions-lunaris-dolby.xml").unlink(missing_ok=True)

    apk_src = extras / "PipaDolby.apk"
    if not apk_src.is_file():
        print("  [Dolby] SKIP PipaDolby.apk (not present in extras)")
        return
    dst_dir = prod_root / "priv-app" / "PipaDolby"
    shutil.rmtree(dst_dir, ignore_errors=True)
    dst_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(apk_src, dst_dir / "PipaDolby.apk")

    perm_dir = prod_root / "etc" / "permissions"
    perm_dir.mkdir(parents=True, exist_ok=True)
    (perm_dir / "privapp-permissions-pipa-dolby.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        "<permissions>\n"
        '    <privapp-permissions package="com.pipa.dolby">\n'
        '        <permission name="android.permission.MODIFY_AUDIO_SETTINGS" />\n'
        '        <permission name="android.permission.WRITE_SECURE_SETTINGS" />\n'
        '        <permission name="android.permission.RECEIVE_BOOT_COMPLETED" />\n'
        "    </privapp-permissions>\n"
        "</permissions>\n",
        encoding="utf-8",
        newline="\n",
    )
    sys_dir = prod_root / "etc" / "sysconfig"
    sys_dir.mkdir(parents=True, exist_ok=True)
    (sys_dir / "preinstalled-packages-platform-dolby.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        "<config>\n"
        '    <install-in-user-type package="com.pipa.dolby">\n'
        '        <install-in user-type="FULL" />\n'
        '        <install-in user-type="PROFILE" />\n'
        "    </install-in-user-type>\n"
        "</config>\n",
        encoding="utf-8",
        newline="\n",
    )
    ov_dir = prod_root / "overlay"
    ov_dir.mkdir(parents=True, exist_ok=True)
    ov_count = 0
    for ov_name in ("PipaDolbyQsOverlay_SystemUI.apk", "PipaDolbyQsOverlay_SystemUIPlugin.apk"):
        ov_src = extras / ov_name
        if ov_src.is_file():
            shutil.copy2(ov_src, ov_dir / ov_name)
            ov_count += 1
    print(f"  [Dolby] Installed PipaDolby.apk (+{ov_count} default QS tile overlays) at /product/priv-app/PipaDolby")


def debloat_pipa_apps(sys_root: Path, prod_root: Path) -> None:
    """Remove unwanted stock bloatware requested for pipa builds (iVideo, WPS Office PC, Email)."""
    removed_root = sys_root.parent.parent / "_removed"
    removed_root.mkdir(parents=True, exist_ok=True)
    targets = [
        ("VideoPlayer", sys_root / "custom" / "app" / "VideoPlayer"),
        ("WPSLauncher", sys_root / "custom" / "app" / "WPSLauncher"),
        ("Email", sys_root / "custom" / "priv-app" / "Email"),
        ("Vivo3rdAlgoService", sys_root / "app" / "Vivo3rdAlgoService"),
        ("Updater", sys_root / "app" / "Updater"),
        ("COTA", sys_root / "app" / "COTA"),
        ("media_updater", sys_root / "media" / "updater"),
    ]
    removed = []
    for name, src_dir in targets:
        if src_dir.is_dir():
            backup = removed_root / name
            shutil.rmtree(backup, ignore_errors=True)
            shutil.move(str(src_dir), str(backup))
            removed.append(name)
    for ov_name in ("PipaEn_Email.apk", "PipaEn_WPSLauncher.apk", "PipaEn_VideoPlayer.apk", "PipaEn_Updater.apk"):
        (prod_root / "overlay" / ov_name).unlink(missing_ok=True)
    if removed:
        print(f"  [Debloat] Removed stock apps: {', '.join(removed)}")


SYSTEMUI_DEFAULT_PERMISSIONS = (
    "android.permission.BLUETOOTH_CONNECT",
    "android.permission.BLUETOOTH_SCAN",
    "android.permission.BLUETOOTH_ADVERTISE",
    "android.permission.READ_PHONE_STATE",
    "android.permission.CAMERA",
    "android.permission.RECORD_AUDIO",
    "android.permission.READ_CONTACTS",
    "android.permission.GET_ACCOUNTS",
    "android.permission.READ_EXTERNAL_STORAGE",
    "android.permission.POST_NOTIFICATIONS",
)


def grant_systemui_default_permissions(prod_root: Path) -> None:
    """Pre-grant runtime permissions required by re-signed SystemUI.apk.

    Re-signing SystemUI.apk with pipa_release.jks excludes it from platform-key
    auto-grants, causing BluetoothAdapter.getBondedDevices() to throw SecurityException
    (missing BLUETOOTH_CONNECT) and crash-loop SystemUI into RescueParty.
    """
    def_dir = prod_root / "etc" / "default-permissions"
    def_dir.mkdir(parents=True, exist_ok=True)
    grants = "".join(
        f'        <permission name="{p}" fixed="false" />\n' for p in SYSTEMUI_DEFAULT_PERMISSIONS
    )
    (def_dir / "default-permissions-pipa-systemui.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        "<exceptions>\n"
        '    <exception package="com.android.systemui">\n'
        f"{grants}"
        "    </exception>\n"
        "</exceptions>\n",
        encoding="utf-8",
        newline="\n",
    )
    print("  [SystemUI] Pre-granted BT/runtime default permissions in /product/etc/default-permissions")


CAMERA_DEFAULT_PERMISSIONS = (
    "android.permission.CAMERA",
    "android.permission.RECORD_AUDIO",
    "android.permission.READ_MEDIA_IMAGES",
    "android.permission.READ_MEDIA_VIDEO",
    "android.permission.READ_MEDIA_AUDIO",
    "android.permission.ACCESS_FINE_LOCATION",
    "android.permission.ACCESS_COARSE_LOCATION",
)


def install_pipa_camera(sys_root: Path, prod_root: Path, sext_root: Path, extras: Path) -> None:
    """Swap vivo's VivoCamera for the pipa HyperOS 3 camera (both are com.android.camera).

    VivoCamera is a plain Camera2 client, but the vivo cameraserver hooks every
    com.android.camera launch into vendor.vivo.hardware.vivocameraprovider
    ("VCE_VivoDevice: registVivoDevice: aidlService mVivoCameraProvider 0x0"). pipa
    ships no such provider, so the process blocks and AMS kills it after the 15 s
    start timeout ("failed to complete startup" ANR) behind a black window.

    The pipa HyperOS camera is the device's own app: same vendor HAL, same camera
    features, standard Camera2 API. The APK in extras/camera is the HyperOS 3 build
    with the miui.* classes it references inlined as shims and re-signed with
    pipa_release.jks, so it does not need a MIUI framework inside the OriginOS image
    (the stock APK would die with NoClassDefFoundError). Only one APK can own the
    com.android.camera package, so VivoCamera has to be removed.
    """
    cam_dir = extras / "camera"
    cam_apk = cam_dir / "MiuiCamera.apk"
    if not cam_apk.is_file():
        print("  [Camera] WARN: extras/camera/MiuiCamera.apk missing - keeping VivoCamera")
        return

    vivo_camera = sys_root / "app" / "VivoCamera"
    if vivo_camera.is_dir():
        # Move it out of the donor instead of deleting, so the stock APK stays recoverable.
        removed_root = sys_root.parent.parent / "_removed"
        removed_root.mkdir(parents=True, exist_ok=True)
        backup = removed_root / "VivoCamera"
        shutil.rmtree(backup, ignore_errors=True)
        shutil.move(str(vivo_camera), str(backup))
        print("  [Camera] Disabled VivoCamera (blocks on vendor.vivo.hardware.vivocameraprovider)")

    cam_dst = prod_root / "priv-app" / "MiuiCamera"
    shutil.rmtree(cam_dst, ignore_errors=True)
    cam_dst.mkdir(parents=True)
    shutil.copy2(cam_apk, cam_dst / "MiuiCamera.apk")

    # libcamera_*_jni.xiaomi.so live in /system_ext/lib64 on a stock pipa and must be
    # advertised as public libraries so the non-platform camera app can dlopen them.
    lib_src = cam_dir / "lib64"
    shipped_libs: list[str] = []
    if lib_src.is_dir():
        sext_lib = sext_root / "lib64"
        sext_lib.mkdir(parents=True, exist_ok=True)
        for so in sorted(lib_src.glob("*.so")):
            shutil.copy2(so, sext_lib / so.name)
            shipped_libs.append(so.name)
    if shipped_libs:
        sext_etc = sext_root / "etc"
        sext_etc.mkdir(parents=True, exist_ok=True)
        (sext_etc / "public.libraries-miuicamera.txt").unlink(missing_ok=True)
        (sext_etc / "public.libraries-xiaomi.txt").write_text(
            "\n".join(shipped_libs) + "\n", encoding="utf-8", newline="\n"
        )

    privapp_src = cam_dir / "privapp-permissions-com.android.camera.xml"
    if privapp_src.is_file():
        perm_dir = prod_root / "etc" / "permissions"
        perm_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(privapp_src, perm_dir / privapp_src.name)

    # Pre-grant the runtime permissions so the camera opens on the first tap instead of
    # showing a permission dialog (the donor ROM has no camera entry that ever asked).
    def_dir = prod_root / "etc" / "default-permissions"
    def_dir.mkdir(parents=True, exist_ok=True)
    grants = "".join(
        f'        <permission name="{p}" fixed="false" />\n' for p in CAMERA_DEFAULT_PERMISSIONS
    )
    (def_dir / "default-permissions-pipa-camera.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        "<exceptions>\n"
        '    <exception package="com.android.camera">\n'
        f"{grants}"
        "    </exception>\n"
        "</exceptions>\n",
        encoding="utf-8",
        newline="\n",
    )
    print(
        "  [Camera] Installed pipa HyperOS 2 MiuiCamera (5.1.001260.0) at /product/priv-app/MiuiCamera"
        f" (+{len(shipped_libs)} system_ext JNI libs, privapp + default grants)"
    )


def patch_cameraserver_binder_hang(sys_root: Path) -> None:
    """Bypass blocking IVivoCameraProvider binder waits across camera services.

    vendor.vivo.hardware.vivocameraprovider.IVivoCameraProvider/default is absent
    on pipa Xiaomi vendor (SELinux find denied + service absent). Without these
    patches, cameraserver hangs inside CameraService::onFirstRef() before
    publishing media.camera, and Camera3Device::getVivoCameraProvider() blocks
    when opening any camera.
    """
    stub_ret0 = bytes.fromhex("3f2303d5e0031f2abf2303d5c0035fd6")  # paciasp; mov w0, wzr; autiasp; ret
    mov_x0_xzr = bytes.fromhex("e0031faa")  # mov x0, xzr

    patches = [
        (
            Path("lib64") / "libvivo.pap.vivocameraprovider.client.so",
            0x4F7C,
            b"\x93\x06\x00\x94",
            mov_x0_xzr,
            "libvivo.pap.vivocameraprovider.client.so@0x4f7c",
        ),
        (
            Path("bin") / "cameraserver",
            0x3F0C60,
            bytes.fromhex("3f2303d5ff0303d1fd7b06a9fc6f07a9"),
            stub_ret0,
            "cameraserver::VivoDevice::registVivoDevice",
        ),
        (
            Path("bin") / "cameraserver",
            0x2F9B3C,
            bytes.fromhex("39750894"),
            mov_x0_xzr,
            "cameraserver::getVivoCameraProvider",
        ),
        (
            Path("lib64") / "libcameraservice.so",
            0x4075E0,
            bytes.fromhex("3f2303d5ff0303d1fd7b06a9fc6f07a9"),
            stub_ret0,
            "libcameraservice::VivoDevice::registVivoDevice",
        ),
        (
            Path("lib64") / "libcameraservice.so",
            0x314BD0,
            bytes.fromhex("6e7b0894"),
            mov_x0_xzr,
            "libcameraservice::getVivoCameraProvider",
        ),
        (
            Path("lib64") / "libvivocameraservice.so",
            0x80348,
            bytes.fromhex("3f2303d5ff4303d1fd7b07a9fc6f08a9"),
            stub_ret0,
            "libvivocameraservice::AidlVivoCameraService::registVivoVif",
        ),
    ]

    by_file: dict[Path, list[tuple[int, bytes, bytes, str]]] = {}
    for rel, off, old_b, new_b, label in patches:
        by_file.setdefault(rel, []).append((off, old_b, new_b, label))

    for rel, entries in by_file.items():
        fpath = sys_root / rel
        if not fpath.is_file():
            continue
        data = bytearray(fpath.read_bytes())
        modified = False
        for off, old_b, new_b, label in entries:
            cur = bytes(data[off : off + len(old_b)])
            if cur == new_b:
                print(f"  [Camera] {label} already patched")
                continue
            if cur != old_b:
                raise RuntimeError(
                    f"Unexpected bytes at 0x{off:x} in {fpath.name}: {cur.hex()} (expected {old_b.hex()})"
                )
            data[off : off + len(new_b)] = new_b
            modified = True
            print(f"  [Camera] Patched {label} @0x{off:x}")
        if modified:
            fpath.write_bytes(data)


def patch_audio_policy_config(sys_root: Path, vendor_extract_root: Path) -> None:
    """Fix AudioPolicyManager fallback to AudioPolicyConfig::setDefault().

    pipa's /vendor/etc/audio/audio_policy_configuration.xml precedes /vendor/etc/
    in Vivo's libaudiopolicycomponents search order, but contains Xiaomi-custom
    tokens (AUDIO_DEVICE_OUT_MULTIROUTE, AUDIO_OUTPUT_FLAG_VIRTUAL_DEEP_BUFFER,
    AUDIO_INPUT_FLAG_INCALL_UPLINK_DOWNLINK, AUDIO_INPUT_FLAG_VOIP_RECORD,
    AUDIO_CHANNEL_IN_7POINT1) not compiled into Vivo's AudioPolicy serializer.
    Deserialization fails with -EINVAL and falls back to AudioPolicyConfig::setDefault()
    which has empty volume curves -> 0 dB full blast output even when muted.

    Redirects Vivo's first search dir (/vendor/etc/audio_policy_configuration,
    38 chars) to /system/etc/audio_policy_configuration (38 chars) and installs a
    cleaned pipa audio_policy_configuration.xml derived from pipa vendor's file.
    """
    src_xml = vendor_extract_root / "vendor" / "etc" / "audio" / "audio_policy_configuration.xml"
    if not src_xml.is_file():
        raise FileNotFoundError(f"Missing pipa vendor audio policy XML: {src_xml}")

    import re
    import xml.etree.ElementTree as ET

    xml_text = src_xml.read_text(encoding="utf-8")
    regex_replacements = [
        (r'[ \t]*<mixPort name="virtual_deep_buffer"[^>]*>.*?</mixPort>\r?\n', ""),
        (r'[ \t]*<mixPort name="uplink downlink input"[^>]*>.*?</mixPort>\r?\n', ""),
        (r'[ \t]*<mixPort name="voip record"[^>]*>.*?</mixPort>\r?\n', ""),
        (r',AUDIO_CHANNEL_IN_7POINT1', ""),
        (r'[ \t]*<devicePort tagName="Multiroute"[^>]*>.*?</devicePort>\r?\n', ""),
        (r',virtual_deep_buffer', ""),
        (r'[ \t]*<route type="mix" sink="Multiroute"[^>]*/>\r?\n', ""),
        (r'[ \t]*<route type="mix" sink="uplink downlink input"[^>]*/>\r?\n', ""),
        (r'[ \t]*<route type="mix" sink="voip record"[^>]*/>\r?\n', ""),
        (
            r'[ \t]*<route type="mix" sink="voip_tx"\s+sources="Built-In Mic,Built-In Back Mic,BT SCO Headset Mic,USB Device In,USB Headset In,Wired Headset Mic"/>\r?\n',
            "",
        ),
    ]
    for pat, new_s in regex_replacements:
        xml_text, n = re.subn(pat, new_s, xml_text, flags=re.DOTALL)
        if n == 0:
            raise RuntimeError(f"Expected audio policy XML pattern not found: {pat!r}")

    for bad_tok in (
        "AUDIO_DEVICE_OUT_MULTIROUTE",
        "AUDIO_OUTPUT_FLAG_VIRTUAL_DEEP_BUFFER",
        "AUDIO_INPUT_FLAG_INCALL_UPLINK_DOWNLINK",
        "AUDIO_INPUT_FLAG_VOIP_RECORD",
        "AUDIO_CHANNEL_IN_7POINT1",
    ):
        if bad_tok in xml_text:
            raise RuntimeError(f"Unsupported token {bad_tok} still present in cleaned audio_policy_configuration.xml")

    ET.fromstring(xml_text)

    out_xml = sys_root / "etc" / "audio_policy_configuration" / "audio_policy_configuration.xml"
    out_xml.parent.mkdir(parents=True, exist_ok=True)
    out_xml.write_text(xml_text, encoding="utf-8", newline="\n")
    print(f"  [Audio] Installed cleaned pipa audio_policy_configuration.xml -> {out_xml}")

    old_dir = b"/vendor/etc/audio_policy_configuration\x00"
    new_dir = b"/system/etc/audio_policy_configuration\x00"
    assert len(old_dir) == len(new_dir)
    for lib_sub in ("lib", "lib64"):
        for so_name in ("libaudiopolicycomponents.so", "libaudiopolicyenginedefault.so"):
            so_path = sys_root / lib_sub / so_name
            if not so_path.is_file():
                continue
            blob = so_path.read_bytes()
            if new_dir in blob:
                print(f"  [Audio] {lib_sub}/{so_name} already patched")
                continue
            cnt = blob.count(old_dir)
            if cnt != 1:
                raise RuntimeError(f"Expected 1 occurrence of audio policy dir in {so_path}, found {cnt}")
            so_path.write_bytes(blob.replace(old_dir, new_dir, 1))
            print(f"  [Audio] Redirected {lib_sub}/{so_name} -> /system/etc/audio_policy_configuration")

    # Bypass Vivo's custom "AUDIO_STREAM_" volumeGroup name filter in EngineBase::processParsingResult
    # (0x28228: cmp x8, #0xd -> b #0x28284) so standard AOSP/QTI volumeGroups (music, voice_call,
    # ring, alarm, etc.) in /vendor/etc/audio_policy_engine_stream_volumes.xml are registered with
    # their DEVICE_CATEGORY_* curves instead of skipped with empty 0.000 dB defaults.
    eng64 = sys_root / "lib64" / "libaudiopolicyenginedefault.so"
    if eng64.is_file():
        eng_blob = bytearray(eng64.read_bytes())
        off = 0x28228
        old_insn = bytes.fromhex("1f3500f1")  # cmp x8, #0xd
        new_insn = bytes.fromhex("17000014")  # b #0x28284
        cur_insn = bytes(eng_blob[off : off + 4])
        if cur_insn == new_insn:
            print("  [Audio] lib64/libaudiopolicyenginedefault.so volumeGroup filter already patched")
        elif cur_insn == old_insn:
            eng_blob[off : off + 4] = new_insn
            eng64.write_bytes(eng_blob)
            print("  [Audio] Bypassed AUDIO_STREAM_ volumeGroup filter in lib64/libaudiopolicyenginedefault.so @0x28228")
        else:
            raise RuntimeError(
                f"Unexpected bytes at 0x{off:x} in {eng64}: {cur_insn.hex()} (expected {old_insn.hex()})"
            )


def patch_camera_launcher_shortcut(donor: Path) -> None:
    """Retarget the pre-baked launcher shortcuts at the HyperOS camera activity.

    The vivo launcher configs hardcode com.android.camera.CameraActivity /
    .CameraLauncher; the HyperOS camera's launcher activity is .Camera, so the
    stock shortcuts would point at a missing component.
    """
    patched_files = 0
    for launcher_dir in (donor / "system" / "system" / "etc" / "launcher", donor / "system" / "oem" / "etc" / "launcher"):
        if not launcher_dir.is_dir():
            continue
        for cfg in sorted(launcher_dir.glob("*.xml")):
            raw = cfg.read_bytes()
            patched = raw.replace(
                b'launcher:className="com.android.camera.CameraActivity"',
                b'launcher:className="com.android.camera.Camera"',
            ).replace(
                b'launcher:className="com.android.camera.CameraLauncher"',
                b'launcher:className="com.android.camera.Camera"',
            )
            if patched != raw:
                cfg.write_bytes(patched)
                patched_files += 1
    if patched_files:
        print(f"  [Camera] Retargeted com.android.camera.CameraActivity -> .Camera in {patched_files} launcher config(s)")


def patch_game_configs(sys_root: Path) -> None:
    """Unlock GPU MEMC/VSR/VAA/XPQ for DPD2345 and add wildcard '*' fallback."""
    cfg_dir = sys_root / "res" / "game" / "config"
    if not cfg_dir.is_dir():
        return

    rules = {
        "memc_config.xml": (
            True,  # skip memc_post_processing / ememc lines
            '    <pkg-list memc_gles="1" memc_vulkan="1" model="DPD2345">\n        <item name="*"/>\n    </pkg-list>\n',
        ),
        "vsr_config.xml": (
            True,  # skip vsr_pp lines
            '    <pkg-list vsr_gles="1" vsr_vulkan="1" model="DPD2345">\n        <item name="*"/>\n    </pkg-list>\n',
        ),
        "vaa_config.xml": (
            False,
            '    <pkg-list vaa_gles="1" vaa_vulkan="1" model="DPD2345">\n        <item name="*"/>\n    </pkg-list>\n',
        ),
        "xpq_config.xml": (
            False,
            '    <pkg-list xpq_gles="1" xpq_vulkan="1" model="DPD2345">\n        <item name="*"/>\n    </pkg-list>\n',
        ),
    }

    for fname, (skip_hw, wildcard_block) in rules.items():
        p = cfg_dir / fname
        if not p.is_file():
            continue
        txt = p.read_text(encoding="utf-8")
        out_lines = []
        for line in txt.splitlines(keepends=True):
            if 'model="' in line and "DPD2345" not in line:
                is_hw_only = skip_hw and any(
                    k in line for k in ("memc_post_processing", "ememc_", "vsr_pp")
                )
                if not is_hw_only:
                    line = re.sub(r'model="([^"]*)"', r'model="\1-DPD2345"', line, count=1)
            out_lines.append(line)
        new_txt = "".join(out_lines)
        if '<item name="*"/>' not in new_txt and "</gameconfig>" in new_txt:
            new_txt = new_txt.replace("</gameconfig>", f"\n{wildcard_block}</gameconfig>")
        p.write_text(new_txt, encoding="utf-8", newline="\n")
    print("  [GameMode] Unlocked memc/vsr/vaa/xpq GPU configs for DPD2345 + '*'")


def patch_oem_props(oem_dir: Path) -> None:
    """Override /oem/*.prop model & marketing name to Xiaomi Pad 6 while preserving DPD2345 HW IDs."""
    prop_updates = {
        ".oem.prop": [
            ("ro.product.model", "Xiaomi Pad 6"),
            ("ro.vivo.internet.name", "Xiaomi Pad 6"),
            ("ro.vivo.market.name", "Xiaomi Pad 6"),
        ],
        "oem.prop": [
            ("ro.product.model", "Xiaomi Pad 6"),
            ("ro.vivo.internet.name", "Xiaomi Pad 6"),
            ("ro.vivo.market.name", "Xiaomi Pad 6"),
        ],
        "vendor.prop": [
            ("ro.vendor.product.model", "Xiaomi Pad 6"),
            ("ro.product.vendor.model", "Xiaomi Pad 6"),
            ("ro.vendor.vivo.internet.name", "Xiaomi Pad 6"),
            ("ro.vendor.vivo.market.name", "Xiaomi Pad 6"),
        ],
    }
    for fname, pairs in prop_updates.items():
        p = oem_dir / fname
        if not p.is_file():
            continue
        lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
        for k, v in pairs:
            lines = set_prop(lines, k, v)
        p.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("  [Identity] Patched /oem/*.prop model/market names -> Xiaomi Pad 6 (kept DPD2345 HW model)")


def patch_identity_props(prop_path: Path) -> None:
    """Apply Xiaomi Pad 6 identity, hostname, sidebar, and surround props to a partition build.prop."""
    if not prop_path.is_file():
        return
    lines = prop_path.read_text(encoding="utf-8", errors="ignore").splitlines()
    for k, v in (
        ("ro.product.model", "Xiaomi Pad 6"),
        ("ro.product.system.model", "Xiaomi Pad 6"),
        ("ro.product.product.model", "Xiaomi Pad 6"),
        ("ro.product.system_ext.model", "Xiaomi Pad 6"),
        ("ro.product.model_for_attestation", "Xiaomi Pad 6"),
        ("ro.vivo.market.name", "Xiaomi Pad 6"),
        ("ro.vivo.internet.name", "Xiaomi Pad 6"),
        ("ro.vendor.vivo.market.name", "Xiaomi Pad 6"),
        ("ro.vendor.vivo.internet.name", "Xiaomi Pad 6"),
        ("ro.vivo.product.release.name", "Xiaomi Pad 6"),
        ("net.hostname", "Xiaomi-Pad-6"),
        ("ro.vivo.software.sidebar", "1"),
        ("ro.vendor.audio.surround.headphone.only", "false"),
        ("persist.sys.vivo.face.unlock.strong", "0"),
    ):
        lines = set_prop(lines, k, v)
    prop_path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def enable_pipa_contextual_search(prod_root: Path) -> None:
    """Declare com.google.android.feature.CONTEXTUAL_SEARCH for Google Circle to Search."""
    perm_dir = prod_root / "etc" / "permissions"
    perm_dir.mkdir(parents=True, exist_ok=True)
    (perm_dir / "pipa_contextual_search.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        "<permissions>\n"
        '    <feature name="com.google.android.feature.CONTEXTUAL_SEARCH" />\n'
        "</permissions>\n",
        encoding="utf-8",
        newline="\n",
    )
    print("  [CTS] Declared com.google.android.feature.CONTEXTUAL_SEARCH")


def _replace_apk_clean(src_apk: Path, dst_dir: Path, apk_name: str) -> bool:
    if not src_apk.is_file():
        return False
    dst_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src_apk, dst_dir / apk_name)
    for pat in ("*.fsv_meta", "*.prof", "*.bprof"):
        for f in dst_dir.glob(pat):
            f.unlink(missing_ok=True)
    shutil.rmtree(dst_dir / "oat", ignore_errors=True)
    return True


def install_patched_apps_and_gms(sys_root: Path, prod_root: Path, extras: Path) -> None:
    """Install patched system APKs (Settings, SystemUI, SystemUIPlugin, UpSlide, Launcher, Calendar, Translate, Assistant, GameCube, vivogame) and Google Play/Velvet."""
    # Remove vivo stub updater (package="com.android.vending") so Play Store (Phonesky.apk) isn't shadowed
    gps_updater = prod_root / "priv-app" / "GooglePlayServicesUpdater"
    if gps_updater.is_dir():
        shutil.rmtree(gps_updater, ignore_errors=True)
        print("  [GMS] Removed GooglePlayServicesUpdater stub (unblocked com.android.vending)")

    targets = [
        (extras / "Settings.apk", sys_root / "priv-app" / "Settings", "Settings.apk"),
        (extras / "SystemUI.apk", sys_root / "priv-app" / "SystemUI", "SystemUI.apk"),
        (extras / "SystemUIPlugin.apk", sys_root / "priv-app" / "SystemUIPlugin", "SystemUIPlugin.apk"),
        (extras / "UpSlide.apk", sys_root / "priv-app" / "UpSlide", "UpSlide.apk"),
        (extras / "BBKLauncher2.apk", sys_root / "app" / "BBKLauncher2", "BBKLauncher2.apk"),
        (extras / "VivoAssistant.apk", sys_root / "app" / "VivoAssistant", "VivoAssistant.apk"),
        (extras / "VivoDaemonService.apk", sys_root / "app" / "VivoDaemonService", "VivoDaemonService.apk"),
        (extras / "GameCube.apk", sys_root / "app" / "GameCube", "GameCube.apk"),
        (extras / "vivogame.apk", sys_root / "custom" / "app" / "vivogame", "vivogame.apk"),
        (extras / "AiTranslateBase.apk", sys_root / "app" / "AiTranslateBase", "AiTranslateBase.apk"),
        (extras / "AiTranslate.apk", sys_root / "custom" / "app" / "AiTranslate", "AiTranslate.apk"),
        (extras / "VivoGallery.apk", sys_root / "app" / "VivoGallery", "VivoGallery.apk"),
        (extras / "google" / "Phonesky" / "Phonesky.apk", prod_root / "priv-app" / "Phonesky", "Phonesky.apk"),
        (extras / "google" / "Velvet" / "Velvet.apk", prod_root / "priv-app" / "Velvet", "Velvet.apk"),
    ]
    installed = []
    for src, dst_dir, name in targets:
        if _replace_apk_clean(src, dst_dir, name):
            installed.append(name)
        else:
            print(f"  [App] WARN: missing staged {src}")
    print(f"  [App] Installed staged APKs & GMS ({len(installed)}): {', '.join(installed)}")


def install_pipa_ime(sys_root: Path, prod_root: Path, extras: Path) -> None:
    """Replace vivo Chinese keyboards (JoviIme, Baidu) with Gboard as system default IME."""
    removed_root = sys_root.parent.parent / "_removed"
    removed_root.mkdir(parents=True, exist_ok=True)
    for ime_dir_name in ("JoviIme", "Baidu"):
        src_ime = sys_root / "priv-app" / ime_dir_name
        if src_ime.is_dir():
            backup = removed_root / ime_dir_name
            shutil.rmtree(backup, ignore_errors=True)
            shutil.move(str(src_ime), str(backup))
            print(f"  [IME] Removed Chinese keyboard /system/priv-app/{ime_dir_name}")

    gboard_src = extras / "Gboard" / "Gboard.apk"
    if not gboard_src.is_file():
        print(f"  [IME] WARN: missing staged {gboard_src}")
        return
    gboard_dst = prod_root / "app" / "Gboard"
    if _replace_apk_clean(gboard_src, gboard_dst, "Gboard.apk"):
        gboard_lib = gboard_dst / "lib" / "arm64"
        gboard_lib.mkdir(parents=True, exist_ok=True)
        n_libs = 0
        with zipfile.ZipFile(gboard_src, "r") as gz:
            for member in gz.namelist():
                if member.startswith("lib/arm64-v8a/") and member.endswith(".so"):
                    (gboard_lib / Path(member).name).write_bytes(gz.read(member))
                    n_libs += 1
        print(f"  [IME] Installed Gboard at /product/app/Gboard (+{n_libs} arm64 native libs)")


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

    fc_lines = [
        l.replace("u:object_r:shaders_cache_file:s0", "u:object_r:system_file:s0")
        for l in fc_cfg.read_text(encoding="utf-8").splitlines()
        if l.strip()
    ]
    fc_seen = {l.split()[0] for l in fc_lines}

    # Drop entries no longer present on disk (using lexists so symlinks stay intact)
    valid_fs = {}
    for rel, line in fs_map.items():
        if rel == "/" or os.path.lexists(part_root / rel.lstrip("/")):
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
            rel_p = "/" + (rel_dir / fn if str(rel_dir) != "." else Path(fn)).as_posix()
            if rel_p not in valid_fs:
                is_bin = "/bin/" in rel_p or "/xbin/" in rel_p or rel_p.endswith(".sh")
                if is_bin:
                    valid_fs[rel_p] = f"{rel_p} 0 2000 0755"
                elif "/lib/" in rel_p and "/app/" in rel_p:
                    valid_fs[rel_p] = f"{rel_p} 0 0 0755"
                else:
                    valid_fs[rel_p] = f"{rel_p} 0 0 0644"
            esc = esc_fc(rel_p)
            if esc not in fc_seen:
                ctx = "u:object_r:system_file:s0"
                if rel_p == "/system/bin/adbd":
                    ctx = "u:object_r:adbd_exec:s0"
                elif ("/lib/" in rel_p or "/lib64/" in rel_p) and rel_p.endswith(".so") and "/app/" not in rel_p and "/priv-app/" not in rel_p:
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
    (mi_dir / "etc" / "build.prop").write_text("# Clean empty mi_ext stub for pipa OriginOS 6\n", encoding="utf-8", newline="\n")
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


def trim_dsu_bloat(sys_root: Path) -> None:
    """Remove optional CN/heavy donor apps so system.img stays safely under DSU limits."""
    sys_sub = sys_root / "system"
    if not sys_sub.is_dir():
        return

    removed = 0
    for rel_dir in ("custom/app", "custom/priv-app"):
        target = sys_sub / rel_dir
        if target.is_dir():
            for child in list(target.iterdir()):
                if child.is_dir():
                    shutil.rmtree(child)
                else:
                    child.unlink()
                removed += 1

    app_trim = [
        "VivoThemeRes",
        "VivoCamera",
        "AlphaCamera",
        "HybridPlatform",
        "AIService",
        "VivoGptAgent",
        "VivoUnionApk",
        "Favorite",
        "FamilyCareLocal",
        "GameCube",
        "GameLib",
        "BBKAppStore",
        "BBKAccount",
        "BBKCloud",
        "VivoTws",
        "VivoAssistant",
        "AIEngine",
        "vivoPay",
        "HiBoard",
        "VoiceWakeup",
        "VoiceRecognition",
        "AgentScreen",
        "AiTranslateBase",
        "SuperCard",
        "Updater",
        "MagazineService",
        "AlipayService",
        "SoterService",
        "vivoPushEngine",
        "vivoDemoVideo",
    ]
    priv_trim = [
        "VivoBrowser",
        "Baidu",
        "AiAgent",
        "VivoShare",
        "VivoBackupRestore",
        "PcSuite",
    ]
    for parent_name, names in (("app", app_trim), ("priv-app", priv_trim)):
        parent = sys_sub / parent_name
        for name in names:
            target = parent / name
            if target.exists():
                shutil.rmtree(target) if target.is_dir() else target.unlink()
                removed += 1

    print(f"DSU trim: removed {removed} optional bloat directories/files")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=str(ROOT / "hos3pad6" / "images"))
    ap.add_argument("--stage", default=str(ROOT / "work" / "originos6_stage"))
    ap.add_argument("--extras", default=str(ROOT / "work" / "extras_originos6"))
    ap.add_argument("--oem-info", default=str(ROOT / "work" / "donor_originos6" / "_oem_info"))
    ap.add_argument("--pipa-vendor", default=str(ROOT / "work" / "donor_originos6" / "_pipa_vendor_full"))
    ap.add_argument("--out", default=str(ROOT / "work" / "output_port_originos6"))
    ap.add_argument("--dsu-zip", required=True)
    ap.add_argument("--debug-adb", action="store_true", help="Enable early boot insecure ADB + bypass vivo vusbd")
    ap.add_argument("--trim-dsu", action="store_true", help="Remove heavy optional CN apps so system.img < 3.5 GB for DSU")
    args = ap.parse_args()

    base_dir = Path(args.base).resolve()
    stage = Path(args.stage).resolve()
    donor = stage / "donor"
    cfg_dir = donor / "config"
    extras = Path(args.extras).resolve()
    oem_info = Path(args.oem_info).resolve()
    pipa_vendor = Path(args.pipa_vendor).resolve()
    out_dir = Path(args.out).resolve()
    out_imgs = out_dir / "images"
    out_imgs.mkdir(parents=True, exist_ok=True)

    print("[1/4] Copying untouched pipa firmware, KernelSU-Next boot, vendor, odm, and patched vbmeta*...")
    for p in FASTBOOT_PARTITIONS + ["vendor", "odm"]:
        shutil.copy2(base_dir / f"{p}.img", out_imgs / f"{p}.img")
    enforce_vbmeta_disable_flags(out_imgs / "vbmeta.img")
    enforce_vbmeta_disable_flags(out_imgs / "vbmeta_system.img")

    print("[2/4] Applying OriginOS 6 pipa hardware bridges, /oem+/vgc merge, KernelSU & Smali JARs...")
    prod = donor / "product"
    sext = donor / "system_ext"
    sys_part = donor / "system"
    sys_root = sys_part / "system"

    # Merge /oem and /vgc partitions directly into system/oem and system/vgc
    shutil.copytree(oem_info / "oem_root" / "oem", sys_part / "oem", dirs_exist_ok=True)
    patch_oem_props(sys_part / "oem")
    shutil.copytree(oem_info / "vgc_root" / "vgc", sys_part / "vgc", dirs_exist_ok=True)
    print("  [OEM/VGC] Merged /oem and /vgc trees into system/{oem,vgc}")

    # Patch VINTF compatibility_matrix.device.xml optionality for missing vivo/QTI HALs
    patch_vintf_device_matrix(sys_root / "etc" / "vintf" / "compatibility_matrix.device.xml", pipa_vendor)

    # Patch init & ADB scripts
    patch_init_scripts(sys_part, prod, debug_adb=args.debug_adb)
    if args.trim_dsu:
        trim_dsu_bloat(sys_part)

    # Transplant displayconfig from hos3pad6 base product.img
    base_tmp = stage / "_base_extract"
    shutil.rmtree(base_tmp, ignore_errors=True)
    base_tmp.mkdir(parents=True)
    run_cmd([str(EXTRACT_EROFS), "-i", "product.img", "-X", "/etc/displayconfig", "-r", "-f", "-s", "-o", str(base_tmp)], cwd=base_dir)
    dc_dst = prod / "etc" / "displayconfig"
    shutil.rmtree(dc_dst, ignore_errors=True)
    shutil.copytree(base_tmp / "product" / "etc" / "displayconfig", dc_dst)
    shutil.rmtree(base_tmp, ignore_errors=True)
    for dc_xml in dc_dst.glob("display_id_*.xml"):
        dc_txt = dc_xml.read_text(encoding="utf-8")
        if '<highBrightnessMode enabled="true">' in dc_txt:
            dc_txt = dc_txt.replace('<highBrightnessMode enabled="true">', '<highBrightnessMode enabled="false">')
            dc_xml.write_text(dc_txt, encoding="utf-8", newline="\n")
    print("  [Display] Transplanted pipa product/etc/displayconfig (HBM unlocked to full 1.0 range)")

    # Install PipaOriginHardwareOverlay.apk + English UI RRO overlays + KernelSU-Next Manager v3.4.2
    (prod / "overlay").mkdir(parents=True, exist_ok=True)
    shutil.copy2(extras / "PipaOriginHardwareOverlay.apk", prod / "overlay" / "PipaOriginHardwareOverlay.apk")
    for old_ov in (prod / "overlay").glob("PipaEn_*.apk"):
        old_ov.unlink()
    en_ov_dir = extras / "en_overlays"
    if en_ov_dir.is_dir():
        en_apks = sorted(en_ov_dir.glob("PipaEn_*.apk"))
        for ov_apk in en_apks:
            shutil.copy2(ov_apk, prod / "overlay" / ov_apk.name)
        print(f"  [Locale] Installed {len(en_apks)} English RRO overlays in /product/overlay")
    ksu_src = ROOT / "work" / "extras" / "KernelSU.apk"
    ksu_dst = prod / "app" / "KernelSU"
    ksu_dst.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ksu_src, ksu_dst / "KernelSU.apk")
    ksu_lib = ksu_dst / "lib" / "arm64"
    ksu_lib.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ksu_src, "r") as kz:
        for member in kz.namelist():
            if member.startswith("lib/arm64-v8a/") and member.endswith(".so"):
                (ksu_lib / Path(member).name).write_bytes(kz.read(member))
    print("  [App] Installed KernelSU-Next APK + arm64 native libs")

    # Install patched UpSlide.apk (fixes QuickAppConfiguration.m0 null Handler NPE)
    upslide_src = extras / "UpSlide.apk"
    upslide_dst = sys_root / "priv-app" / "UpSlide"
    if upslide_src.is_file() and upslide_dst.is_dir():
        shutil.copy2(upslide_src, upslide_dst / "UpSlide.apk")
        (upslide_dst / "UpSlide.apk.fsv_meta").unlink(missing_ok=True)
        shutil.rmtree(upslide_dst / "oat", ignore_errors=True)
        print("  [App] Installed patched UpSlide.apk (cleared UpSlide/oat)")

    # Install patched FaceUnlock.apk (guards null FaceManager when no face HAL exists)
    face_src = extras / "FaceUnlock.apk"
    face_dst = sys_root / "app" / "FaceUnlock"
    if face_src.is_file() and face_dst.is_dir():
        shutil.copy2(face_src, face_dst / "FaceUnlock.apk")
        (face_dst / "FaceUnlock.apk.fsv_meta").unlink(missing_ok=True)
        shutil.rmtree(face_dst / "oat", ignore_errors=True)
        print("  [App] Installed patched FaceUnlock.apk (cleared FaceUnlock/oat)")

    # Register pipa_release.jks signer so re-signed platform APKs (e.g. UpSlide, FaceUnlock) get seinfo=platform
    patch_mac_permissions(
        sys_root / "etc" / "selinux" / "plat_mac_permissions.xml",
        ROOT / "work" / "extras" / "pipa_release.jks",
    )
    patch_bluetooth_property_contexts(sext / "etc" / "selinux" / "system_ext_property_contexts")
    se_cil = sext / "etc" / "selinux" / "system_ext_sepolicy.cil"
    if se_cil.is_file():
        cil_txt = se_cil.read_text(encoding="utf-8")
        if "(typeattributeset hal_micharge_client (system_server))" not in cil_txt:
            se_cil.write_text(
                cil_txt.rstrip() + "\n(typeattributeset hal_micharge_client (system_server))\n",
                encoding="utf-8",
                newline="\n",
            )
            print("  [SELinux] Allowed system_server -> hal_micharge_client in system_ext_sepolicy.cil")
    enable_vivo_face_features(prod)
    install_pipa_face_service(prod, extras)
    install_pipa_dolby(prod, extras)
    grant_systemui_default_permissions(prod)
    enable_pipa_contextual_search(prod)
    install_pipa_camera(sys_root, prod, sext, extras)
    patch_cameraserver_binder_hang(sys_root)
    patch_audio_policy_config(sys_root, pipa_vendor)
    patch_camera_launcher_shortcut(donor)
    patch_game_configs(sys_root)
    install_patched_apps_and_gms(sys_root, prod, extras)
    install_pipa_ime(sys_root, prod, extras)
    debloat_pipa_apps(sys_root, prod)

    # Install patched services.jar, vivo-services.jar, com.android.wm.shell.jar and clear stale ART/oat caches
    fw_dir = sys_root / "framework"
    oat64 = fw_dir / "oat" / "arm64"
    for jar_name in ("services.jar", "vivo-services.jar", "com.android.wm.shell.jar"):
        jar_src = extras / jar_name
        if not jar_src.is_file():
            continue
        shutil.copy2(jar_src, fw_dir / jar_name)
        for ext in (".fsv_meta", ".prof", ".bprof"):
            (fw_dir / f"{jar_name}{ext}").unlink(missing_ok=True)
        stem = jar_name[:-4]
        for stale_ext in (".art", ".art.fsv_meta", ".odex", ".odex.fsv_meta", ".vdex", ".vdex.fsv_meta"):
            (oat64 / f"{stem}{stale_ext}").unlink(missing_ok=True)

    # Patch build.props
    patch_origin_build_prop(sys_root / "build.prop", "system", debug_adb=args.debug_adb)
    patch_origin_build_prop(sext / "etc" / "build.prop", "system_ext", debug_adb=args.debug_adb)
    patch_origin_build_prop(prod / "etc" / "build.prop", "product", debug_adb=args.debug_adb)
    patch_identity_props(sys_root / "build.prop")
    patch_identity_props(sext / "etc" / "build.prop")
    patch_identity_props(prod / "etc" / "build.prop")

    print("[3/4] Reconciling configs and building EROFS images...")
    epoch = str(int(time.time()))
    for p in ("system", "system_ext", "product"):
        fs_cfg, fc_ctx = reconcile_configs(p, donor, cfg_dir)
        uuid = "73fbcbc8-c941-55c6-a927-5eaa41dad5dd"
        # Uncompressed EROFS avoids Linux 5.10 z_erofs_lz4_decompress -EIO (-5) on >4K extents
        run_cmd([
            str(MKFS_EROFS), "-b", "4096", "-T", epoch, "-U", uuid,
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
    print(f"[SUCCESS] OriginOS 6 pipa port ready: {out_dir}")
    print(f"          DSU ZIP: {dsu_out} ({dsu_out.stat().st_size} B)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
