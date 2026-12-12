from __future__ import annotations

import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(r"c:\Users\Imtiaz\Desktop\Projetcs\Port Analysis Pipa")
BUILD = ROOT / "work" / "originos6_stage" / "_pipadolby_build"
SRC = BUILD / "apk_src"
SDK = Path(os.environ["LOCALAPPDATA"]) / "Android" / "Sdk"
BT = SDK / "build-tools" / "36.1.0"
ANDROID_JAR = SDK / "platforms" / "android-36" / "android.jar"
KEYSTORE = ROOT / "work" / "extras" / "pipa_release.jks"
OUT_APK = ROOT / "work" / "extras_originos6" / "PipaDolby.apk"


def run(cmd: list[str | Path]) -> None:
    print("+", " ".join(str(x) for x in cmd))
    subprocess.run([str(x) for x in cmd], check=True)


def main() -> int:
    obj = BUILD / "apk_obj"
    if obj.exists():
        shutil.rmtree(obj)
    cls_dir = obj / "classes"
    dex_dir = obj / "dex"
    cls_dir.mkdir(parents=True)
    dex_dir.mkdir(parents=True)

    res_zip = obj / "res.zip"
    run([
        BT / "aapt2.exe",
        "compile",
        "--dir", SRC / "res",
        "-o", res_zip,
    ])

    base_apk = obj / "base.apk"
    run([
        BT / "aapt2.exe",
        "link",
        "-o", base_apk,
        "-I", ANDROID_JAR,
        "--manifest", SRC / "AndroidManifest.xml",
        "--min-sdk-version", "31",
        "--target-sdk-version", "36",
        "-R", res_zip,
        "--auto-add-overlay",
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
        for p in sorted(dex_dir.glob("*.dex")):
            zout.write(p, p.name, compress_type=zipfile.ZIP_DEFLATED)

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

    qs_tile = "custom(com.pipa.dolby/.DolbyTileService)"
    build_qs_overlay(
        obj,
        pkg="com.pipa.dolby.qs.systemui",
        target_pkg="com.android.systemui",
        out_apk=OUT_APK.parent / "PipaDolbyQsOverlay_SystemUI.apk",
        strings_by_dir={
            "values": {
                "quick_settings_tiles_default": (
                    f"wifi,cellular,5g,bluetooth,vibrate_mode,flashlight,speedup,moonlight,offline,"
                    f"portrait_mode,monster_mode,eye_mode,auto_color_temp,night_mode,silent_mode,"
                    f"smart_short,hotspot,zen_mode,calculator,game_mode,location,lower_power_mode,"
                    f"scanner,connect_computer,split_screen,nfc,camera,vivo_share,floatingball,{qs_tile}"
                ),
            },
            "values-sw640dp-400dpi": {
                "vivo_quick_settings_tiles_default": (
                    f"upnp_server,lower_power_mode,portrait_mode,speedup,camera,smart_short,flashlight,location,{qs_tile}"
                ),
            },
        },
    )
    build_qs_overlay(
        obj,
        pkg="com.pipa.dolby.qs.systemuiplugin",
        target_pkg="com.vivo.systemuiplugin",
        out_apk=OUT_APK.parent / "PipaDolbyQsOverlay_SystemUIPlugin.apk",
        strings_by_dir={
            "values": {
                "quick_settings_tiles_default": (
                    f"wifi,cellular,5g,bluetooth,vibrate_mode,flashlight,speedup,moonlight,offline,"
                    f"portrait_mode,monster_mode,eye_mode,auto_color_temp,night_mode,silent_mode,"
                    f"smart_short,hotspot,zen_mode,calculator,game_mode,location,lower_power_mode,"
                    f"scanner,out_screen_lock,connect_computer,record,split_screen,nfc,camera,"
                    f"vivo_share,floatingball,{qs_tile}"
                ),
                "quick_settings_tiles_default_custom": (
                    f"wifi,bluetooth,vibrate_mode,portrait_mode,flashlight,split_screen,offline,"
                    f"cellular,5g,eye_mode,auto_color_temp,night_mode,silent_mode,smart_short,"
                    f"location,vivo_share,scanner,out_screen_lock,connect_computer,record,speedup,"
                    f"moonlight,calculator,{qs_tile}"
                ),
                "vivo_quick_settings_tiles_default": (
                    f"upnp_server,lower_power_mode,portrait_mode,performance_mode,camera,smart_short,flashlight,vivo_share,{qs_tile}"
                ),
                "vivo_quick_settings_tiles_default_eye_mode": (
                    f"bluetooth,location,lower_power_mode,portrait_mode,speedup,eye_mode,smart_short,flashlight,{qs_tile}"
                ),
            },
        },
    )
    return 0


def build_qs_overlay(
    obj_root: Path,
    pkg: str,
    target_pkg: str,
    out_apk: Path,
    strings_by_dir: dict[str, dict[str, str]],
) -> None:
    ov_dir = obj_root / pkg
    res_dir = ov_dir / "res"
    for vdir, items in strings_by_dir.items():
        vd = res_dir / vdir
        vd.mkdir(parents=True, exist_ok=True)
        entries = "".join(f'    <string name="{k}" translatable="false">{v}</string>\n' for k, v in items.items())
        (vd / "strings.xml").write_text(
            '<?xml version="1.0" encoding="utf-8"?>\n<resources>\n' + entries + "</resources>\n",
            encoding="utf-8",
        )
    manifest = ov_dir / "AndroidManifest.xml"
    manifest.write_text(
        f'<?xml version="1.0" encoding="utf-8"?>\n'
        f'<manifest xmlns:android="http://schemas.android.com/apk/res/android"\n'
        f'    package="{pkg}"\n'
        f'    android:versionCode="1"\n'
        f'    android:versionName="1.0">\n'
        f'    <uses-sdk android:minSdkVersion="31" android:targetSdkVersion="36" />\n'
        f'    <application android:hasCode="false" />\n'
        f'    <overlay android:targetPackage="{target_pkg}" android:isStatic="true" android:priority="9999" />\n'
        f'</manifest>\n',
        encoding="utf-8",
    )
    res_zip = ov_dir / "res.zip"
    unaligned = ov_dir / "unaligned.apk"
    aligned = ov_dir / "aligned.apk"
    run([BT / "aapt2.exe", "compile", "--dir", res_dir, "-o", res_zip])
    run([
        BT / "aapt2.exe", "link", "-o", unaligned, "-I", ANDROID_JAR,
        "--manifest", manifest, "--min-sdk-version", "31", "--target-sdk-version", "36",
        "-R", res_zip, "--auto-add-overlay",
    ])
    run([BT / "zipalign.exe", "-f", "-P", "16", "4", unaligned, aligned])
    run([
        BT / "apksigner.bat", "sign",
        "--ks", KEYSTORE, "--ks-pass", "pass:pipaport123", "--key-pass", "pass:pipaport123",
        "--ks-key-alias", "pipakey", "--v1-signing-enabled", "true",
        "--v2-signing-enabled", "true", "--v3-signing-enabled", "true",
        "--out", out_apk, aligned,
    ])
    print("BUILT QS OVERLAY:", out_apk, out_apk.stat().st_size)


if __name__ == "__main__":
    sys.exit(main())
