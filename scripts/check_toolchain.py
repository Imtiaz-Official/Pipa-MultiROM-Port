#!/usr/bin/env python3
"""Verify all Windows ROM porting & reverse-engineering tools for Xiaomi Pad 6 (pipa)."""

import importlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"


def check_file(label: str, path: Path) -> bool:
    ok = path.exists()
    status = "OK" if ok else "MISSING"
    print(f"  [{status:7}] {label:32} -> {path}")
    return ok


def check_py_mod(mod_name: str, label: str = "") -> bool:
    try:
        m = importlib.import_module(mod_name)
        ver = getattr(m, "__version__", "installed")
        print(f"  [{'OK':7}] Python {label or mod_name:25} -> {ver}")
        return True
    except Exception as exc:
        print(f"  [{'MISSING':7}] Python {label or mod_name:25} -> {exc}")
        return False


def main() -> int:
    print(f"=== Pipa Porting & RE Toolchain Check ({ROOT}) ===\n")
    all_ok = True

    print("1. EROFS & Partition Binaries:")
    for name, rel in [
        ("mkfs.erofs", "erofs/mkfs.erofs.exe"),
        ("extract.erofs", "erofs/extract.erofs.exe"),
        ("dump.erofs", "erofs/dump.erofs.exe"),
        ("fsck.erofs", "erofs/fsck.erofs.exe"),
        ("payload-dumper-go", "bin/payload-dumper-go.exe"),
        ("magiskboot", "bin/magiskboot.exe"),
        ("avbtool.py", "bin/avbtool.py"),
        ("7za", "bin/7za.exe"),
        ("adb", "bin/adb.exe"),
        ("fastboot", "bin/fastboot.exe"),
    ]:
        all_ok &= check_file(name, TOOLS / rel)

    print("\n2. APK / DEX / Smali / Native RE Engines:")
    for name, rel in [
        ("apktool launcher", "bin/apktool.cmd"),
        ("apktool 3.0.3 JAR", "jars/apktool.jar"),
        ("baksmali 3.0.9 JAR", "jars/baksmali-3.0.9.jar"),
        ("smali 3.0.9 JAR", "jars/smali-3.0.9.jar"),
        ("jadx 1.5.7 CLI", "jadx/bin/jadx.bat"),
        ("jadx-headless-mcp 0.8.0", "jars/jadx-headless-mcp-0.8.0-all.jar"),
        ("Ghidra 12.2 PUBLIC", "ghidra_12.2_PUBLIC/ghidraRun.bat"),
    ]:
        all_ok &= check_file(name, TOOLS / rel)

    print("\n3. Python Porting & Binary Libraries:")
    for mod, lbl in [
        ("fdt", "fdt (DTB/DTBO parser)"),
        ("lief", "lief (ELF/PE patcher)"),
        ("lz4", "lz4"),
        ("zstandard", "zstandard"),
        ("brotli", "brotli"),
        ("google.protobuf", "protobuf"),
        ("Crypto", "pycryptodome"),
    ]:
        all_ok &= check_py_mod(mod, lbl)

    print("\n4. REA CLI & Antigravity Providers:")
    rea_cmd = shutil.which("rea")
    if not rea_cmd:
        print("  [MISSING] rea CLI not found on PATH")
        all_ok = False
    else:
        proc = subprocess.run(
            [rea_cmd, "doctor", "--client", "antigravity", "--skill", "--json"],
            capture_output=True,
            text=True,
        )
        if proc.returncode == 0:
            doc = json.loads(proc.stdout)
            healthy = doc.get("healthy", False)
            provs = [p["id"] for p in doc.get("providerInspections", []) if p.get("available")]
            skill_state = doc.get("identity", {}).get("skill", {}).get("state")
            print(f"  [{'OK' if healthy else 'WARN':7}] rea doctor healthy={healthy}, skill={skill_state}, available_engines={provs}")
            all_ok &= bool(healthy)
        else:
            print(f"  [WARN   ] rea doctor exited {proc.returncode}")
            all_ok = False

    print("\nRESULT:", "ALL TOOLS READY" if all_ok else "SOME CHECKS FAILED")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
