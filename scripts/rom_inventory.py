#!/usr/bin/env python3
"""Inventory removable apps (debloat candidates) and inspect boot.img root/KSU capabilities."""

import argparse
import gzip
import io
import os
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXTRACT_EROFS = ROOT / "tools" / "erofs" / "extract.erofs.exe"

# Common Xiaomi / HyperOS safe-to-remove telemetry, ad, bloat, and optional preinstalled app folder names
KNOWN_TELEMETRY_ADS = {
    "MSA-Global", "MSA", "AnalyticsCore", "MiuiDaemon", "MiuiBugReport", "HybridAccessory",
    "HybridPlatform", "Joyose", "PartnerBookmarksProvider", "Facebook", "FBAppManager",
    "FBInstaller", "FBServices", "MiCreditInStub", "YellowPage", "SoterService",
    "IFAAService", "PaymentService_Global", "ThirdAppAssistantGlobal", "MIServiceGlobal",
    "DeviceInfoQR", "MIUIGuardProviderGlobal", "MIUICleanMasterGlobal-cleaner",
}

KNOWN_OPTIONAL_XIAOMI = {
    "MIBrowserGlobal_builtin_before_2021", "MIBrowserGlobal", "MiBrowser",
    "MIUIMusicGlobalPad", "MIUIVideoPlayer", "MIUIFileExplorerGlobal",
    "MiuiCalendarGlobalPad", "Calendar", "Creation", "GlobalWPSLITE",
    "SmartHome", "MiPCExpend", "MIUIThemeManagerGlobal", "AiAsstVision",
    "MIUIAICR", "MiuiCit", "CameraTools_beta", "Backup",
}

KNOWN_OPTIONAL_GOOGLE = {
    "GoogleOne_arm64", "GoogleNews_xhdpi", "YouTube", "YTMusic", "Videos",
    "Maps", "Drive", "Gmail2", "Meet", "Photos", "CalendarGoogle_arm64",
    "GoogleContacts", "GoogleAssistant", "Messages_arm64_xhdpi", "Wellbeing",
    "FamilyLinkParentalControls", "talkback", "VelvetCtS", "Chrome",
}


def to_rel_posix(p: Path) -> str:
    return os.path.relpath(p.resolve(), ROOT.resolve()).replace("\\", "/")


def inspect_boot_root_state(boot_img: Path) -> dict:
    info = {
        "present": False,
        "kernel_banner": None,
        "ksu_variant": None,
        "ksu_in_ikconfig": False,
        "ksu_in_binary": False,
        "susfs": False,
        "magisk_ramdisk": False,
    }
    if not boot_img.exists():
        return info
    info["present"] = True
    with open(boot_img, "rb") as f:
        hdr = f.read(4096)
        ksize, rsize = struct.unpack_from("<2I", hdr, 8)
        kbytes = f.read(ksize)
        rbytes = f.read(min(rsize, 4 * 1024 * 1024))
    m = re.search(rb"Linux version \d+\.\d+[^\x00\n]{10,350}", kbytes)
    if m:
        info["kernel_banner"] = m.group(0).decode("utf-8", "replace").strip()

    # 1. Check IKCONFIG (note: stealth KSU builds often strip CONFIG_KSU from IKCONFIG)
    st = kbytes.find(b"IKCFG_ST")
    ed = kbytes.find(b"IKCFG_ED", st if st >= 0 else 0)
    if st >= 0 and ed > st:
        cfg = gzip.GzipFile(fileobj=io.BytesIO(kbytes[st + 8 : ed])).read().decode("utf-8", "replace")
        info["ksu_in_ikconfig"] = "CONFIG_KSU=y" in cfg
        if "CONFIG_KSU_SUSFS=y" in cfg:
            info["susfs"] = True

    # 2. Always inspect raw kernel binary strings/symbols directly (works even when IKCONFIG hides KSU)
    if b"drivers/kernelsu/" in kbytes or b"KernelSU:" in kbytes or b"[ksu_driver]" in kbytes:
        info["ksu_in_binary"] = True
        if b"sukisu" in kbytes.lower() or b"bc15871e38832c22147b4a0715271f0f99b8853f7438411f21d06f85c4e24982" in kbytes.lower():
            info["ksu_variant"] = "SukiSU"
        elif b"KSU_BRANCH" in kbytes or b"ksu_fdwrapper" in kbytes or b"79e590113c4c4c0c222978e413a5faa801666957b1212a328e46c00c69821bf7" in kbytes.lower():
            info["ksu_variant"] = "KernelSU-Next"
        else:
            info["ksu_variant"] = "KernelSU"
    if b"susfs" in kbytes.lower():
        info["susfs"] = True
    if b"magiskinit" in rbytes or b".backup/.magisk" in rbytes:
        info["magisk_ramdisk"] = True
    return info


def scan_apps_from_images(img_dir: Path) -> dict[str, list[tuple[str, str]]]:
    categories: dict[str, list[tuple[str, str]]] = {
        "telemetry_ads_bloat": [],
        "preinstalled_data_apps": [],
        "optional_xiaomi_apps": [],
        "optional_google_apps": [],
        "other_apps": [],
    }
    with tempfile.TemporaryDirectory(dir=str(ROOT / "work")) as tmp:
        tmp_path = Path(tmp)
        for part in ("system", "system_ext", "product", "mi_ext"):
            img = img_dir / f"{part}.img"
            if not img.exists():
                continue
            subprocess.run(
                [str(EXTRACT_EROFS), "-i", to_rel_posix(img), "-x", "--only-cfg", "-f", "-s", "-o", to_rel_posix(tmp_path)],
                cwd=str(ROOT),
                check=True,
                capture_output=True,
            )
            cfg = tmp_path / "config" / f"{part}_fs_config"
            if not cfg.exists():
                continue
            seen = set()
            for line in cfg.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                p = line.split()[0]
                if not p.endswith(".apk"):
                    continue
                for bucket in ("/data-app/", "/app/", "/priv-app/"):
                    if bucket in p:
                        after = p.split(bucket, 1)[1]
                        app_folder = after.split("/", 1)[0]
                        app_rel = f"{part}:{p.rsplit('/', 1)[0]}"
                        if (part, app_folder, bucket) in seen:
                            break
                        seen.add((part, app_folder, bucket))
                        if bucket == "/data-app/":
                            categories["preinstalled_data_apps"].append((app_folder, app_rel))
                        elif app_folder in KNOWN_TELEMETRY_ADS:
                            categories["telemetry_ads_bloat"].append((app_folder, app_rel))
                        elif app_folder in KNOWN_OPTIONAL_XIAOMI:
                            categories["optional_xiaomi_apps"].append((app_folder, app_rel))
                        elif app_folder in KNOWN_OPTIONAL_GOOGLE:
                            categories["optional_google_apps"].append((app_folder, app_rel))
                        else:
                            categories["other_apps"].append((app_folder, app_rel))
                        break
    return categories


def main() -> int:
    ap = argparse.ArgumentParser(description="List removable apps and boot root/KSU state in a ROM images folder.")
    ap.add_argument("--images", required=True, help="Directory containing partition .img files (e.g. hos3pad6/images)")
    args = ap.parse_args()

    img_dir = Path(args.images).resolve()
    boot_info = inspect_boot_root_state(img_dir / "boot.img")
    cats = scan_apps_from_images(img_dir)

    print(f"=== ROM Inventory & Customization Report: {img_dir} ===\n")
    if boot_info["present"]:
        print("Boot / Kernel Root Status:")
        print(f"  Kernel Banner  : {boot_info['kernel_banner']}")
        print(f"  Built-in KSU   : {boot_info['ksu_in_binary']} (Variant: {boot_info['ksu_variant'] or 'None'}, IKCONFIG exposed: {boot_info['ksu_in_ikconfig']}, SUSFS: {boot_info['susfs']})")
        print(f"  Magisk Ramdisk : {boot_info['magisk_ramdisk']}\n")

    labels = [
        ("telemetry_ads_bloat", "1. Recommended Debloat (Ads / Telemetry / Bloat)"),
        ("preinstalled_data_apps", "2. Preinstalled User Data-Apps (/data-app)"),
        ("optional_xiaomi_apps", "3. Optional Xiaomi Apps"),
        ("optional_google_apps", "4. Optional Google Apps"),
    ]
    for key, title in labels:
        items = sorted(cats[key])
        print(f"{title} ({len(items)}):")
        for name, loc in items:
            print(f"  - {name:38} [{loc}]")
        print()

    print(f"5. Core / Other System & Priv-Apps: {len(cats['other_apps'])} packages (kept by default)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
