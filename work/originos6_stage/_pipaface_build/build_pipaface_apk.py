from __future__ import annotations

import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(r"c:\Users\Imtiaz\Desktop\Projetcs\Port Analysis Pipa")
BUILD = ROOT / "work" / "originos6_stage" / "_pipaface_build"
SRC = BUILD / "apk_src"
SDK = Path(os.environ["LOCALAPPDATA"]) / "Android" / "Sdk"
BT = SDK / "build-tools" / "36.1.0"
ANDROID_JAR = SDK / "platforms" / "android-36" / "android.jar"
KEYSTORE = ROOT / "work" / "extras" / "pipa_release.jks"
OUT_APK = ROOT / "work" / "extras_originos6" / "PipaFaceService.apk"


def run(cmd: list[str]) -> None:
    print("+", " ".join(str(x) for x in cmd))
    subprocess.run([str(x) for x in cmd], check=True)


def main() -> None:
    obj = BUILD / "apk_obj"
    if obj.exists():
        shutil.rmtree(obj)
    cls_dir = obj / "classes"
    dex_dir = obj / "dex"
    cls_dir.mkdir(parents=True)
    dex_dir.mkdir(parents=True)

    base_apk = obj / "base.apk"
    run([
        BT / "aapt2.exe",
        "link",
        "-o", base_apk,
        "-I", ANDROID_JAR,
        "--manifest", SRC / "AndroidManifest.xml",
        "--min-sdk-version", "31",
        "--target-sdk-version", "36",
    ])

    java_files = sorted(str(p) for p in (SRC / "src").rglob("*.java"))
    javac_exe = Path(shutil.which("javac") or "javac")
    run([
        javac_exe,
        "--release", "17",
        "-cp", ANDROID_JAR,
        "-d", cls_dir,
        *java_files,
    ])

    class_files = sorted(str(p) for p in cls_dir.rglob("*.class"))
    run([
        BT / "d8.bat",
        "--release",
        "--min-api", "31",
        "--lib", ANDROID_JAR,
        "--output", dex_dir,
        *class_files,
    ])

    raw_apk = obj / "raw.apk"
    with zipfile.ZipFile(base_apk, "r") as zin, zipfile.ZipFile(raw_apk, "w") as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            zi = zipfile.ZipInfo(item.filename)
            zi.compress_type = zipfile.ZIP_STORED if item.filename == "resources.arsc" else zipfile.ZIP_DEFLATED
            zout.writestr(zi, data)

        # Add classes.dex
        for p in sorted(dex_dir.glob("*.dex")):
            zout.write(p, p.name, compress_type=zipfile.ZIP_DEFLATED)

        # Store model & arm64-v8a native libs UNCOMPRESSED so zero extraction overhead + direct native mmap
        zout.write(BUILD / "model_file", "assets/model_file", compress_type=zipfile.ZIP_STORED)

        for so_name in (
            "libpipaface_shm.so",
            "libmegface.so",
            "libFaceDetectCA.so",
            "libMegviiUnlock.so",
            "libMegviiUnlock-jni-1.2.so",
        ):
            zout.write(
                BUILD / so_name,
                f"lib/arm64-v8a/{so_name}",
                compress_type=zipfile.ZIP_STORED,
            )

    aligned_apk = obj / "aligned.apk"
    run([BT / "zipalign.exe", "-f", "-P", "16", "4", raw_apk, aligned_apk])
    run([BT / "zipalign.exe", "-c", "-P", "16", "4", aligned_apk])

    OUT_APK.parent.mkdir(parents=True, exist_ok=True)
    run([
        BT / "apksigner.bat",
        "sign",
        "--ks", KEYSTORE,
        "--ks-pass", "pass:pipaport123",
        "--key-pass", "pass:pipaport123",
        "--ks-key-alias", "pipakey",
        "--v1-signing-enabled", "true",
        "--v2-signing-enabled", "true",
        "--v3-signing-enabled", "true",
        "--out", OUT_APK,
        aligned_apk,
    ])
    run([BT / "apksigner.bat", "verify", "--verbose", OUT_APK])
    print("BUILT & VERIFIED:", OUT_APK, OUT_APK.stat().st_size)


if __name__ == "__main__":
    main()
