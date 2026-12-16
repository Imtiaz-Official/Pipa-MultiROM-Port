#!/usr/bin/env python3
"""Patch OriginOS 6 services.jar and vivo-services.jar Smali cleanly and rebuild framework JARs."""

import os
import re
import shutil
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APKTOOL = ROOT / "tools" / "jars" / "apktool.jar"
ZIPALIGN = Path(os.environ["LOCALAPPDATA"]) / "Android" / "Sdk" / "build-tools" / "36.1.0" / "zipalign.exe"
FW_ORIG = ROOT / "work" / "donor_originos6" / "_fw_chk" / "system" / "system" / "framework"
SMALI_ROOT = ROOT / "work" / "originos6_stage" / "_smali"
OUT_EXTRAS = ROOT / "work" / "extras_originos6"


def replace_method(filepath: Path, sig_prefix: str, new_body: str) -> None:
    txt = filepath.read_text(encoding="utf-8")
    pat = re.compile(
        r"(\.method [^\n]*" + re.escape(sig_prefix) + r"[^\n]*\n)(.*?)(\n\.end method)",
        re.S,
    )
    matches = list(pat.finditer(txt))
    if len(matches) != 1:
        raise RuntimeError(f"Expected 1 match for {sig_prefix} in {filepath}, got {len(matches)}")
    m = matches[0]
    first_line = m.group(1)
    # Idempotency check if already patched verbatim
    new_txt = txt[: m.start()] + first_line + new_body + m.group(3) + txt[m.end() :]
    filepath.write_text(new_txt, encoding="utf-8", newline="\n")
    print(f"  [Smali] {filepath.name} :: {sig_prefix}")


def rebuild_framework_jar(name: str) -> None:
    orig_jar = FW_ORIG / name
    smali_dir = SMALI_ROOT / name[:-4]
    built_raw = SMALI_ROOT / f"{name[:-4]}_apktool.jar"
    repacked = SMALI_ROOT / f"{name[:-4]}_repack.jar"
    final_jar = OUT_EXTRAS / name

    subprocess.run(
        ["java", "-jar", str(APKTOOL), "b", str(smali_dir), "-o", str(built_raw)],
        check=True,
    )

    # Combine newly assembled classes*.dex (ZIP_STORED) with original non-dex resources/flags
    with zipfile.ZipFile(built_raw, "r") as znew, zipfile.ZipFile(orig_jar, "r") as zorig, zipfile.ZipFile(repacked, "w") as zout:
        dex_names = sorted(n for n in znew.namelist() if n.startswith("classes") and n.endswith(".dex"))
        for dn in dex_names:
            zi = zipfile.ZipInfo(dn)
            zi.compress_type = zipfile.ZIP_STORED
            zout.writestr(zi, znew.read(dn), compress_type=zipfile.ZIP_STORED)
        for info in zorig.infolist():
            if info.filename.startswith("classes") and info.filename.endswith(".dex"):
                continue
            zi = zipfile.ZipInfo(info.filename)
            zi.compress_type = zipfile.ZIP_DEFLATED if info.compress_type != zipfile.ZIP_STORED else zipfile.ZIP_STORED
            zout.writestr(zi, zorig.read(info.filename), compress_type=zi.compress_type)

    OUT_EXTRAS.mkdir(parents=True, exist_ok=True)
    subprocess.run([str(ZIPALIGN), "-f", "-p", "4", str(repacked), str(final_jar)], check=True)
    built_raw.unlink(missing_ok=True)
    repacked.unlink(missing_ok=True)
    print(f"  [Built] {final_jar} ({final_jar.stat().st_size} B)")


def main() -> None:
    s = SMALI_ROOT / "services"
    v = SMALI_ROOT / "vivo-services"

    print("[1/2] Patching services.jar Smali...")
    # Disable FLAG_SECURE
    replace_method(
        s / "smali_classes3" / "com" / "android" / "server" / "wm" / "WindowState.smali",
        "isSecureLocked()Z",
        "    .locals 1\n\n    const/4 v0, 0x0\n\n    return v0",
    )

    # CorePatch: signature + downgrade bypasses
    pmsu = s / "smali_classes2" / "com" / "android" / "server" / "pm" / "PackageManagerServiceUtils.smali"
    replace_method(
        pmsu,
        "compareSignatures(Landroid/content/pm/SigningDetails;Landroid/content/pm/SigningDetails;)I",
        "    .locals 1\n\n    const/4 v0, 0x0\n\n    return v0",
    )
    replace_method(
        pmsu,
        "verifySignatures(Lcom/android/server/pm/PackageSetting;Lcom/android/server/pm/SharedUserSetting;Lcom/android/server/pm/PackageSetting;Landroid/content/pm/SigningDetails;ZZZ)Z",
        "    .locals 1\n\n    const/4 v0, 0x0\n\n    return v0",
    )
    replace_method(
        pmsu,
        "checkDowngrade(JI[Ljava/lang/String;[ILandroid/content/pm/PackageInfoLite;)V",
        "    .locals 0\n\n    return-void",
    )
    replace_method(
        pmsu,
        "isDowngradePermitted(IZ)Z",
        "    .locals 1\n\n    const/4 v0, 0x1\n\n    return v0",
    )

    # Safe-boot privapp permission allowlist bypass
    pmsi = s / "smali_classes2" / "com" / "android" / "server" / "pm" / "permission" / "PermissionManagerServiceImpl.smali"
    replace_method(
        pmsi,
        "checkPrivilegedPermissionAllowlist(Lcom/android/server/pm/pkg/AndroidPackage;Lcom/android/server/pm/pkg/PackageStateInternal;Lcom/android/server/pm/permission/Permission;)Z",
        "    .locals 1\n\n    const/4 v0, 0x1\n\n    return v0",
    )
    def _append_sig_packages(txt: str, var_reg: str, pkg_reg: str, grant_lbl: str, done_lbl: str, label: str) -> tuple[str, bool]:
        changed = False
        if '"com.vivo.translator"' not in txt:
            old_cam = (
                f'    const-string {var_reg}, "com.android.camera"\n\n'
                f'    invoke-virtual {{{var_reg}, {pkg_reg}}}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z\n\n'
                f'    move-result {var_reg}\n\n'
                f'    if-eqz {var_reg}, :{done_lbl}'
            )
            new_cam = (
                f'    const-string {var_reg}, "com.android.camera"\n\n'
                f'    invoke-virtual {{{var_reg}, {pkg_reg}}}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z\n\n'
                f'    move-result {var_reg}\n\n'
                f'    if-nez {var_reg}, :{grant_lbl}\n\n'
                f'    const-string {var_reg}, "com.vivo.translator"\n\n'
                f'    invoke-virtual {{{var_reg}, {pkg_reg}}}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z\n\n'
                f'    move-result {var_reg}\n\n'
                f'    if-eqz {var_reg}, :{done_lbl}'
            )
            if old_cam not in txt:
                raise RuntimeError(f"{label} cam block not found")
            txt = txt.replace(old_cam, new_cam, 1)
            changed = True
        extra_pkgs = (
            "com.vivo.translator.base",
            "com.bbk.launcher2",
            "com.vivo.gallery",
            "com.bbk.calendar",
            "com.vivo.assistant",
            "com.pipa.dolby",
            "com.pipa.facehal",
        )
        if '"com.bbk.launcher2"' not in txt:
            trans_tail = (
                f'    const-string {var_reg}, "com.vivo.translator"\n\n'
                f'    invoke-virtual {{{var_reg}, {pkg_reg}}}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z\n\n'
                f'    move-result {var_reg}\n\n'
                f'    if-eqz {var_reg}, :{done_lbl}'
            )
            chain = [
                f'    const-string {var_reg}, "com.vivo.translator"\n\n'
                f'    invoke-virtual {{{var_reg}, {pkg_reg}}}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z\n\n'
                f'    move-result {var_reg}\n\n'
                f'    if-nez {var_reg}, :{grant_lbl}'
            ]
            for i_p, pkg_name in enumerate(extra_pkgs):
                branch = f"if-eqz {var_reg}, :{done_lbl}" if i_p == len(extra_pkgs) - 1 else f"if-nez {var_reg}, :{grant_lbl}"
                chain.append(
                    f'    const-string {var_reg}, "{pkg_name}"\n\n'
                    f'    invoke-virtual {{{var_reg}, {pkg_reg}}}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z\n\n'
                    f'    move-result {var_reg}\n\n'
                    f'    {branch}'
                )
            if trans_tail not in txt:
                raise RuntimeError(f"{label} translator tail not found")
            txt = txt.replace(trans_tail, "\n\n".join(chain), 1)
            changed = True
        if '"com.vivo.daemonService"' not in txt:
            face_tail = (
                f'    const-string {var_reg}, "com.pipa.facehal"\n\n'
                f'    invoke-virtual {{{var_reg}, {pkg_reg}}}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z\n\n'
                f'    move-result {var_reg}\n\n'
                f'    if-eqz {var_reg}, :{done_lbl}'
            )
            new_daemon_tail = (
                f'    const-string {var_reg}, "com.pipa.facehal"\n\n'
                f'    invoke-virtual {{{var_reg}, {pkg_reg}}}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z\n\n'
                f'    move-result {var_reg}\n\n'
                f'    if-nez {var_reg}, :{grant_lbl}\n\n'
                f'    const-string {var_reg}, "com.vivo.daemonService"\n\n'
                f'    invoke-virtual {{{var_reg}, {pkg_reg}}}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z\n\n'
                f'    move-result {var_reg}\n\n'
                f'    if-eqz {var_reg}, :{done_lbl}'
            )
            if face_tail not in txt:
                raise RuntimeError(f"{label} pipa.facehal tail not found")
            txt = txt.replace(face_tail, new_daemon_tail, 1)
            changed = True
        return txt, changed

    pmsi_txt, pmsi_changed = _append_sig_packages(
        pmsi.read_text(encoding="utf-8"),
        "v5",
        "v4",
        "cond_sig_grant",
        "cond_sig_done",
        "PermissionManagerServiceImpl.shouldGrantPermissionBySignature",
    )
    if pmsi_changed:
        pmsi.write_text(pmsi_txt, encoding="utf-8", newline="\n")
        print("  [Smali] PermissionManagerServiceImpl.smali :: allowed P2/Pipa re-signed APKs signature permissions")

    app_id_pol = s / "smali_classes2" / "com" / "android" / "server" / "permission" / "access" / "permission" / "AppIdPermissionPolicy.smali"
    app_id_txt, app_id_changed = _append_sig_packages(
        app_id_pol.read_text(encoding="utf-8"),
        "v1",
        "v0",
        "cond_pipa_sig_grant",
        "cond_pipa_sig_done",
        "AppIdPermissionPolicy.shouldGrantPermissionBySignature",
    )
    if app_id_changed:
        app_id_pol.write_text(app_id_txt, encoding="utf-8", newline="\n")
        print("  [Smali] AppIdPermissionPolicy.smali :: allowed P2/Pipa re-signed APKs signature permissions")

    # Bypass DLC ADB lock
    replace_method(
        s / "smali" / "com" / "android" / "server" / "adb" / "AdbDebuggingManager.smali",
        "isDlcControlled()Z",
        "    .locals 1\n\n    const/4 v0, 0x0\n\n    return v0",
    )

    # Fix false Vivo LastMode / LowBattery 30s shutdown on non-Vivo health HALs:
    # Xiaomi health HAL passes real uA/uV in maxChargingCurrentMicroamps/Voltage,
    # whose bit 20 sets mLastmodeflag=1 -> triggers SuperPowerSave 30s shutdown dialog!
    bs = s / "smali" / "com" / "android" / "server" / "BatteryService.smali"
    replace_method(
        bs,
        "getCurrentLastModeStatus()I",
        "    .locals 1\n\n    const/4 v0, 0x0\n\n    return v0",
    )
    bs_txt = bs.read_text(encoding="utf-8")
    old_mask_block = (
        "    const/high16 v3, -0x10000000\n\n"
        "    and-int/2addr v3, v0\n\n"
        "    iput v3, p1, Landroid/hardware/health/HealthInfo;->maxChargingCurrentMicroamps:I\n\n"
        "    .line 978\n"
        "    const/high16 v3, -0x10000\n\n"
        "    and-int/2addr v3, v1\n\n"
        "    iput v3, p1, Landroid/hardware/health/HealthInfo;->maxChargingVoltageMicrovolts:I\n\n"
        "    .line 980\n"
        "    iget-boolean v3, p0, Lcom/android/server/BatteryService;->mUpdatesStopped:Z\n\n"
        "    if-nez v3, :cond_0\n\n"
        "    .line 982\n"
        "    and-int/lit8 v3, v0, 0xf\n\n"
        "    iput v3, p0, Lcom/android/server/BatteryService;->mEngine:I\n\n"
        "    .line 983\n"
        "    shr-int/lit8 v3, v0, 0x4\n\n"
        "    and-int/lit8 v3, v3, 0xf\n\n"
        "    iput v3, p0, Lcom/android/server/BatteryService;->mChargingSpeed:I\n\n"
        "    .line 984\n"
        "    shr-int/lit8 v3, v0, 0x8\n\n"
        "    and-int/lit8 v3, v3, 0x1\n\n"
        "    iput v3, p0, Lcom/android/server/BatteryService;->mBoardTempStatus:I\n\n"
        "    .line 985\n"
        "    shr-int/lit8 v3, v0, 0x9\n\n"
        "    and-int/lit8 v3, v3, 0x1\n\n"
        "    iput v3, p0, Lcom/android/server/BatteryService;->mLowBat:I\n\n"
        "    .line 986\n"
        "    shr-int/lit8 v3, v0, 0xa\n\n"
        "    and-int/lit8 v3, v3, 0x1\n\n"
        "    iput v3, p0, Lcom/android/server/BatteryService;->reverseWirelessChgState:I\n\n"
        "    .line 987\n"
        "    shr-int/lit8 v3, v0, 0xb\n\n"
        "    and-int/lit8 v3, v3, 0x1\n\n"
        "    iput v3, p0, Lcom/android/server/BatteryService;->reverseWirelessChgException:I\n\n"
        "    .line 988\n"
        "    shr-int/lit8 v3, v0, 0xc\n\n"
        "    and-int/lit16 v3, v3, 0xff\n\n"
        "    iput v3, p0, Lcom/android/server/BatteryService;->mAdapterPower:I\n\n"
        "    .line 989\n"
        "    const v3, 0xffff\n\n"
        "    and-int/2addr v3, v1\n\n"
        "    iput v3, p0, Lcom/android/server/BatteryService;->mSocDecimal:I\n\n"
        "    .line 990\n"
        "    shr-int/lit8 v3, v1, 0x10\n\n"
        "    and-int/lit8 v3, v3, 0xf\n\n"
        "    iput v3, p0, Lcom/android/server/BatteryService;->mWlsOtgStatus:I\n\n"
        "    .line 991\n"
        "    shr-int/lit8 v3, v1, 0x14\n\n"
        "    and-int/lit8 v3, v3, 0xf\n\n"
        "    iput v3, p0, Lcom/android/server/BatteryService;->mMdStatus:I\n\n"
        "    .line 993\n"
        "    shr-int/lit8 v3, v0, 0x14\n\n"
        "    and-int/lit8 v3, v3, 0x1\n\n"
        "    iput v3, p0, Lcom/android/server/BatteryService;->mLastmodeflag:I\n\n"
        "    .line 994\n"
        "    shr-int/lit8 v3, v0, 0x15\n\n"
        "    and-int/lit8 v3, v3, 0xf\n\n"
        "    iput v3, p0, Lcom/android/server/BatteryService;->mLastmodekeeptime:I"
    )
    new_mask_block = (
        "    .line 980\n"
        "    iget-boolean v3, p0, Lcom/android/server/BatteryService;->mUpdatesStopped:Z\n\n"
        "    if-nez v3, :cond_0\n\n"
        "    const/4 v3, 0x0\n\n"
        "    iput v3, p0, Lcom/android/server/BatteryService;->mEngine:I\n"
        "    iput v3, p0, Lcom/android/server/BatteryService;->mChargingSpeed:I\n"
        "    iput v3, p0, Lcom/android/server/BatteryService;->mBoardTempStatus:I\n"
        "    iput v3, p0, Lcom/android/server/BatteryService;->mLowBat:I\n"
        "    iput v3, p0, Lcom/android/server/BatteryService;->reverseWirelessChgState:I\n"
        "    iput v3, p0, Lcom/android/server/BatteryService;->reverseWirelessChgException:I\n"
        "    iput v3, p0, Lcom/android/server/BatteryService;->mAdapterPower:I\n"
        "    iput v3, p0, Lcom/android/server/BatteryService;->mSocDecimal:I\n"
        "    iput v3, p0, Lcom/android/server/BatteryService;->mWlsOtgStatus:I\n"
        "    iput v3, p0, Lcom/android/server/BatteryService;->mMdStatus:I\n"
        "    iput v3, p0, Lcom/android/server/BatteryService;->mLastmodeflag:I\n"
        "    iput v3, p0, Lcom/android/server/BatteryService;->mLastmodekeeptime:I"
    )
    old_stop_block = (
        "    :cond_0\n"
        "    and-int/lit8 v3, v0, 0xf\n\n"
        "    iput v3, p0, Lcom/android/server/BatteryService;->mLastEngine:I\n\n"
        "    .line 1005\n"
        "    shr-int/lit8 v3, v0, 0x9\n\n"
        "    and-int/lit8 v3, v3, 0x1\n\n"
        "    iput v3, p0, Lcom/android/server/BatteryService;->mLastLowBat:I\n\n"
        "    .line 1006\n"
        "    shr-int/lit8 v3, v0, 0xc\n\n"
        "    and-int/lit16 v3, v3, 0xff\n\n"
        "    iput v3, p0, Lcom/android/server/BatteryService;->mLastAdapterPower:I"
    )
    new_stop_block = (
        "    :cond_0\n"
        "    const/4 v3, 0x0\n\n"
        "    iput v3, p0, Lcom/android/server/BatteryService;->mLastEngine:I\n"
        "    iput v3, p0, Lcom/android/server/BatteryService;->mLastLowBat:I\n"
        "    iput v3, p0, Lcom/android/server/BatteryService;->mLastAdapterPower:I"
    )
    if old_mask_block in bs_txt:
        bs_txt = bs_txt.replace(old_mask_block, new_mask_block, 1)
        print("  [Smali] BatteryService.smali :: preserved real uA/uV & cleared Vivo telemetry flags")
    elif new_mask_block not in bs_txt:
        raise RuntimeError("BatteryService update() mask block not found")
    if old_stop_block in bs_txt:
        bs_txt = bs_txt.replace(old_stop_block, new_stop_block, 1)
    elif new_stop_block not in bs_txt:
        raise RuntimeError("BatteryService update() cond_0 block not found")
    bs.write_text(bs_txt, encoding="utf-8", newline="\n")

    # Disable Jovi / BlueLM Copilot long-press power timer in SingleKeyGestureDetector
    skg = s / "smali_classes2" / "com" / "android" / "server" / "policy" / "SingleKeyGestureDetector.smali"
    skg_txt = skg.read_text(encoding="utf-8")
    old_skg_block = (
        "    const/16 v3, 0x1a\n\n"
        "    if-ne v1, v3, :cond_b\n\n"
        "    const-string/jumbo v1, \"vos\""
    )
    new_skg_block = (
        "    const/16 v3, 0x1a\n\n"
        "    goto :cond_b\n\n"
        "    const-string/jumbo v1, \"vos\""
    )
    if old_skg_block in skg_txt:
        skg.write_text(skg_txt.replace(old_skg_block, new_skg_block, 1), encoding="utf-8", newline="\n")
        print("  [Smali] SingleKeyGestureDetector.smali :: skipped MSG_KEY_LONG_PRESS_FOR_JOVI")
    elif new_skg_block not in skg_txt:
        raise RuntimeError("SingleKeyGestureDetector Jovi power block not found")

    # Default USB screen-unlocked configuration -> File Transfer ("mtp") instead of Charging ("")
    usb_h = s / "smali_classes3" / "com" / "android" / "server" / "usb" / "UsbDeviceManager$UsbHandler.smali"
    usb_txt = usb_h.read_text(encoding="utf-8")
    old_usb_block = (
        "    const-string/jumbo v6, \"usb-screen-unlocked-config-%d\"\n\n"
        "    invoke-static {v4, v6, v5}, Ljava/lang/String;->format(Ljava/util/Locale;Ljava/lang/String;[Ljava/lang/Object;)Ljava/lang/String;\n\n"
        "    move-result-object v4\n\n"
        "    .line 864\n"
        "    const-string v5, \"\"\n\n"
        "    invoke-interface {v3, v4, v5}, Landroid/content/SharedPreferences;->getString(Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;"
    )
    new_usb_block = (
        "    const-string/jumbo v6, \"usb-screen-unlocked-config-%d\"\n\n"
        "    invoke-static {v4, v6, v5}, Ljava/lang/String;->format(Ljava/util/Locale;Ljava/lang/String;[Ljava/lang/Object;)Ljava/lang/String;\n\n"
        "    move-result-object v4\n\n"
        "    .line 864\n"
        "    const-string v5, \"mtp\"\n\n"
        "    invoke-interface {v3, v4, v5}, Landroid/content/SharedPreferences;->getString(Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;"
    )
    if old_usb_block in usb_txt:
        usb_h.write_text(usb_txt.replace(old_usb_block, new_usb_block, 1), encoding="utf-8", newline="\n")
        print("  [Smali] UsbDeviceManager$UsbHandler.smali :: default screen-unlocked USB -> mtp")
    elif new_usb_block not in usb_txt:
        raise RuntimeError("UsbDeviceManager$UsbHandler unlocked config block not found")

    print("[2/2] Patching vivo-services.jar Smali...")
    # Allow ADB cleanly without switching to vivo vusbd
    replace_method(
        v / "smali" / "com" / "android" / "server" / "usb" / "VivoUsbHandlerImpl.smali",
        "isAdbAllowed()Z",
        "    .locals 1\n\n    const/4 v0, 0x1\n\n    return v0",
    )
    replace_method(
        v / "smali" / "com" / "android" / "server" / "usb" / "VivoUsbHandlerLegacyImpl.smali",
        "applyVivoAdbFunction(Ljava/lang/String;J)Ljava/lang/String;",
        '    .locals 0\n    .param p1, "functions"    # Ljava/lang/String;\n    .param p2, "usbFunction"    # J\n\n    return-object p1',
    )

    # Fix NPE on launcher/SystemUI app launches when vivo_multi_task_mode == 0 and Freeform is unsupported:
    # VivoActivityTaskManagerServiceImpl.isNeedVivoFreeFormOpen() calls getVivoFreeformTasks().iterator()
    # without a null check, throwing NPE -> ActivityStarter returns -96 (START_CANCELED).
    vftc = v / "smali" / "com" / "android" / "server" / "wm" / "VivoFreeformTaskController.smali"
    vftc_txt = vftc.read_text(encoding="utf-8")
    old_vftc_block = (
        ".method public getVivoFreeformTasks(I)Ljava/util/List;\n"
        "    .locals 6\n"
        "    .param p1, \"displayId\"    # I\n"
        "    .annotation system Ldalvik/annotation/Signature;\n"
        "        value = {\n"
        "            \"(I)\",\n"
        "            \"Ljava/util/List<\",\n"
        "            \"Landroid/os/Bundle;\",\n"
        "            \">;\"\n"
        "        }\n"
        "    .end annotation\n\n"
        "    .line 1352\n"
        "    iget-object v0, p0, Lcom/android/server/wm/VivoFreeformTaskController;->mWmService:Lcom/android/server/wm/WindowManagerService;\n\n"
        "    invoke-virtual {v0}, Lcom/android/server/wm/WindowManagerService;->isVivoFreeformFeatureSupport()Z\n\n"
        "    move-result v0\n\n"
        "    if-nez v0, :cond_0\n\n"
        "    .line 1353\n"
        "    const/4 v0, 0x0\n\n"
        "    return-object v0"
    )
    new_vftc_block = (
        ".method public getVivoFreeformTasks(I)Ljava/util/List;\n"
        "    .locals 6\n"
        "    .param p1, \"displayId\"    # I\n"
        "    .annotation system Ldalvik/annotation/Signature;\n"
        "        value = {\n"
        "            \"(I)\",\n"
        "            \"Ljava/util/List<\",\n"
        "            \"Landroid/os/Bundle;\",\n"
        "            \">;\"\n"
        "        }\n"
        "    .end annotation\n\n"
        "    .line 1352\n"
        "    iget-object v0, p0, Lcom/android/server/wm/VivoFreeformTaskController;->mWmService:Lcom/android/server/wm/WindowManagerService;\n\n"
        "    invoke-virtual {v0}, Lcom/android/server/wm/WindowManagerService;->isVivoFreeformFeatureSupport()Z\n\n"
        "    move-result v0\n\n"
        "    if-nez v0, :cond_0\n\n"
        "    .line 1353\n"
        "    new-instance v0, Ljava/util/ArrayList;\n\n"
        "    invoke-direct {v0}, Ljava/util/ArrayList;-><init>()V\n\n"
        "    return-object v0"
    )
    if old_vftc_block in vftc_txt:
        vftc.write_text(vftc_txt.replace(old_vftc_block, new_vftc_block, 1), encoding="utf-8", newline="\n")
        print("  [Smali] VivoFreeformTaskController.smali :: getVivoFreeformTasks(I) returns empty ArrayList when unsupported")
    elif new_vftc_block not in vftc_txt:
        raise RuntimeError("VivoFreeformTaskController.getVivoFreeformTasks(I) target block not found")
    else:
        print("  [Smali] VivoFreeformTaskController.smali :: getVivoFreeformTasks(I) already patched")

    # Disable BlueLM Copilot launch on hardware Power long-press so system power_button_long_press (Power Menu / Assistant) handles it
    replace_method(
        v / "smali" / "com" / "android" / "server" / "policy" / "VivoInputPolicy.smali",
        "startJoviVoiceByPowerKey()Z",
        "    .locals 3\n\n    const/4 v0, 0x0\n\n    iput-boolean v0, p0, Lcom/android/server/policy/VivoInputPolicy;->mPowerKeyHandledByJovi:Z\n\n    return v0",
    )

    # Default PHONE_MAX_PUBLIC_FPS to 144Hz if property isn't populated yet
    gc = v / "smali" / "com" / "vivo" / "services" / "rrm" / "GlobalConfigs.smali"
    gc_txt = gc.read_text(encoding="utf-8")
    old_gc_block = "    const-string/jumbo v0, \"persist.vivo.phone.fps_max\"\n\n    const/16 v3, 0x78"
    new_gc_block = "    const-string/jumbo v0, \"persist.vivo.phone.fps_max\"\n\n    const/16 v3, 0x90"
    if old_gc_block in gc_txt:
        gc.write_text(gc_txt.replace(old_gc_block, new_gc_block, 1), encoding="utf-8", newline="\n")
        print("  [Smali] GlobalConfigs.smali :: PHONE_MAX_PUBLIC_FPS fallback -> 144")

    # Prevent XML reqFps/touchMinFps/touchMaxFps rules from capping UI/HiBoard/apps below 120Hz in Smart mode
    # and skip XML FPS rules in fixed high-refresh modes (mode != 1).
    wr = v / "smali" / "com" / "vivo" / "services" / "rrm" / "WindowRequestManager$WindowRequest.smali"
    wr_txt = wr.read_text(encoding="utf-8")
    old_wr_head_raw = (
        "    if-eqz p3, :cond_4\n\n"
        "    .line 1286\n"
        "    iget-object v1, p3, Landroid/util/Pair;->first:Ljava/lang/Object;\n\n"
        "    check-cast v1, Lcom/vivo/services/rrm/WindowRequestManager$SettingItem;\n\n"
        "    .line 1287\n"
        "    .local v1, \"xmlSetting\":Lcom/vivo/services/rrm/WindowRequestManager$SettingItem;\n"
        "    if-eqz v0, :cond_1"
    )
    old_wr_head_v1 = (
        "    if-eqz p3, :cond_4\n\n"
        "    .line 1286\n"
        "    iget-object v1, p3, Landroid/util/Pair;->first:Ljava/lang/Object;\n\n"
        "    check-cast v1, Lcom/vivo/services/rrm/WindowRequestManager$SettingItem;\n\n"
        "    .line 1287\n"
        "    .local v1, \"xmlSetting\":Lcom/vivo/services/rrm/WindowRequestManager$SettingItem;\n"
        "    const/4 v2, 0x1\n\n"
        "    if-ne p4, v2, :cond_skip_fps_rules\n\n"
        "    iget-object v2, p3, Landroid/util/Pair;->second:Ljava/lang/Object;\n\n"
        "    const-string v3, \"*\"\n\n"
        "    invoke-virtual {v3, v2}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z\n\n"
        "    move-result v2\n\n"
        "    if-eqz v2, :cond_allow_req_fps\n\n"
        "    iget v2, v1, Lcom/vivo/services/rrm/WindowRequestManager$SettingItem;->reqFps:I\n\n"
        "    const/16 v3, 0x5a\n\n"
        "    if-lt v2, v3, :cond_2\n\n"
        "    :cond_allow_req_fps\n"
        "    if-eqz v0, :cond_1"
    )
    new_wr_head_v2 = (
        "    if-eqz p3, :cond_4\n\n"
        "    .line 1286\n"
        "    iget-object v1, p3, Landroid/util/Pair;->first:Ljava/lang/Object;\n\n"
        "    check-cast v1, Lcom/vivo/services/rrm/WindowRequestManager$SettingItem;\n\n"
        "    .line 1287\n"
        "    .local v1, \"xmlSetting\":Lcom/vivo/services/rrm/WindowRequestManager$SettingItem;\n"
        "    const/4 v2, 0x1\n\n"
        "    if-ne p4, v2, :cond_skip_fps_rules_v2\n\n"
        "    iget v2, v1, Lcom/vivo/services/rrm/WindowRequestManager$SettingItem;->reqFps:I\n\n"
        "    const/16 v3, 0x78\n\n"
        "    if-lt v2, v3, :cond_2\n\n"
        "    if-eqz v0, :cond_1"
    )
    old_wr_touch_raw = (
        "    :cond_2\n"
        "    iget v2, v1, Lcom/vivo/services/rrm/WindowRequestManager$SettingItem;->touchMinFps:I\n\n"
        "    iput v2, p0, Lcom/vivo/services/rrm/WindowRequestManager$WindowRequest;->touchMinFps:I\n\n"
        "    .line 1294\n"
        "    iget v2, v1, Lcom/vivo/services/rrm/WindowRequestManager$SettingItem;->touchMaxFps:I\n\n"
        "    iput v2, p0, Lcom/vivo/services/rrm/WindowRequestManager$WindowRequest;->touchMaxFps:I\n\n"
        "    .line 1295\n"
        "    iget v2, v1, Lcom/vivo/services/rrm/WindowRequestManager$SettingItem;->configBits:I"
    )
    old_wr_touch_v1 = (
        "    :cond_2\n"
        "    iget v2, v1, Lcom/vivo/services/rrm/WindowRequestManager$SettingItem;->touchMinFps:I\n\n"
        "    iput v2, p0, Lcom/vivo/services/rrm/WindowRequestManager$WindowRequest;->touchMinFps:I\n\n"
        "    .line 1294\n"
        "    iget v2, v1, Lcom/vivo/services/rrm/WindowRequestManager$SettingItem;->touchMaxFps:I\n\n"
        "    iput v2, p0, Lcom/vivo/services/rrm/WindowRequestManager$WindowRequest;->touchMaxFps:I\n\n"
        "    .line 1295\n"
        "    :cond_skip_fps_rules\n"
        "    iget v2, v1, Lcom/vivo/services/rrm/WindowRequestManager$SettingItem;->configBits:I"
    )
    new_wr_touch_v2 = (
        "    :cond_2\n"
        "    const/16 v3, 0x78\n\n"
        "    iget v2, v1, Lcom/vivo/services/rrm/WindowRequestManager$SettingItem;->touchMinFps:I\n\n"
        "    if-lt v2, v3, :cond_skip_tmin_v2\n\n"
        "    iput v2, p0, Lcom/vivo/services/rrm/WindowRequestManager$WindowRequest;->touchMinFps:I\n\n"
        "    :cond_skip_tmin_v2\n"
        "    .line 1294\n"
        "    iget v2, v1, Lcom/vivo/services/rrm/WindowRequestManager$SettingItem;->touchMaxFps:I\n\n"
        "    if-lt v2, v3, :cond_skip_fps_rules_v2\n\n"
        "    iput v2, p0, Lcom/vivo/services/rrm/WindowRequestManager$WindowRequest;->touchMaxFps:I\n\n"
        "    .line 1295\n"
        "    :cond_skip_fps_rules_v2\n"
        "    iget v2, v1, Lcom/vivo/services/rrm/WindowRequestManager$SettingItem;->configBits:I"
    )
    if ":cond_skip_fps_rules_v2" not in wr_txt:
        if old_wr_head_v1 in wr_txt and old_wr_touch_v1 in wr_txt:
            wr_txt = wr_txt.replace(old_wr_head_v1, new_wr_head_v2, 1).replace(old_wr_touch_v1, new_wr_touch_v2, 1)
        elif old_wr_head_raw in wr_txt and old_wr_touch_raw in wr_txt:
            wr_txt = wr_txt.replace(old_wr_head_raw, new_wr_head_v2, 1).replace(old_wr_touch_raw, new_wr_touch_v2, 1)
        else:
            raise RuntimeError("WindowRequestManager$WindowRequest.smali XML block not found")
        wr.write_text(wr_txt, encoding="utf-8", newline="\n")
        print("  [Smali] WindowRequestManager$WindowRequest.smali :: blocked <120Hz XML throttling")
    else:
        print("  [Smali] WindowRequestManager$WindowRequest.smali :: already patched (v2)")

    # Never drop landscape tablet windows to 60Hz via AdjustFpsByWindowOrientation
    replace_method(
        v / "smali" / "com" / "vivo" / "services" / "rrm" / "PhysicalDisplay.smali",
        "needAdjusterFpsByWindowOrientation(Lcom/vivo/services/rrm/WindowRequestManager$WindowRequest;Z)Z",
        "    .locals 1\n    .param p1, \"nowRequest\"    # Lcom/vivo/services/rrm/WindowRequestManager$WindowRequest;\n    .param p2, \"onlySurfaceViewChanged\"    # Z\n\n    const/4 v0, 0x0\n\n    return v0",
    )

    # Default vivo_screen_refresh_rate_mode fallback to 144Hz (0x90) if unset (keep v2=1 for mode != 1 check)
    uso = v / "smali" / "com" / "vivo" / "services" / "rrm" / "GlobalConfigs$UserSettingObserver.smali"
    uso_txt = uso.read_text(encoding="utf-8")
    old_uso = (
        "    const-string/jumbo v1, \"vivo_screen_refresh_rate_mode\"\n\n"
        "    const/4 v2, 0x1\n\n"
        "    invoke-static {v0, v1, v2}, Landroid/provider/Settings$Global;->getInt(Landroid/content/ContentResolver;Ljava/lang/String;I)I"
    )
    new_uso = (
        "    const-string/jumbo v1, \"vivo_screen_refresh_rate_mode\"\n\n"
        "    const/4 v2, 0x1\n\n"
        "    const/16 v3, 0x90\n\n"
        "    invoke-static {v0, v1, v3}, Landroid/provider/Settings$Global;->getInt(Landroid/content/ContentResolver;Ljava/lang/String;I)I"
    )
    if new_uso not in uso_txt:
        if old_uso not in uso_txt:
            raise RuntimeError("GlobalConfigs$UserSettingObserver.updateRefreshRateMode fallback anchor not found")
        uso.write_text(uso_txt.replace(old_uso, new_uso, 1), encoding="utf-8", newline="\n")
        print("  [Smali] GlobalConfigs$UserSettingObserver.smali :: default mode fallback -> 144Hz")
    else:
        print("  [Smali] GlobalConfigs$UserSettingObserver.smali :: default mode fallback already 144Hz")

    # 6. Wire PipaFaceHal 2D RGB camera Face Unlock bridge into services.jar
    auth_svc = s / "smali" / "com" / "android" / "server" / "biometrics" / "AuthService.smali"
    auth_txt = auth_svc.read_text(encoding="utf-8")
    old_auth_guard = (
        "    if-eqz p1, :cond_0\n\n"
        "    array-length v0, p1\n\n"
        "    if-nez v0, :cond_1\n\n"
        "    :cond_0\n"
        "    if-eqz p0, :cond_4\n\n"
        "    array-length v0, p0\n\n"
        "    if-nez v0, :cond_1\n\n"
        "    move-object v5, p0\n\n"
        "    move-object v3, p1\n\n"
        "    move-object v4, p2\n\n"
        "    move-object v6, p3\n\n"
        "    goto :goto_3"
    )
    new_auth_guard = (
        "    if-nez p3, :cond_1\n\n"
        "    move-object v5, p0\n\n"
        "    move-object v3, p1\n\n"
        "    move-object v4, p2\n\n"
        "    move-object v6, p3\n\n"
        "    goto :goto_3"
    )
    if "if-nez p3, :cond_1" not in auth_txt:
        if old_auth_guard not in auth_txt:
            raise RuntimeError("AuthService.registerFaceSensors guard not found")
        auth_svc.write_text(auth_txt.replace(old_auth_guard, new_auth_guard, 1), encoding="utf-8", newline="\n")
        print("  [Smali] AuthService.smali :: enabled FaceService authenticator registration")

    fsw = s / "smali" / "com" / "android" / "server" / "biometrics" / "sensors" / "face" / "FaceService$FaceServiceWrapper.smali"
    new_filter_hal = (
        "    .locals 5\n"
        "    .param p1, \"faceSensorConfigurations\"    # Landroid/hardware/face/FaceSensorConfigurations;\n"
        "    .annotation system Ldalvik/annotation/Signature;\n"
        "        value = {\n"
        "            \"(\",\n"
        "            \"Landroid/hardware/face/FaceSensorConfigurations;\",\n"
        "            \")\",\n"
        "            \"Landroid/util/Pair<\",\n"
        "            \"Ljava/lang/String;\",\n"
        "            \"[\",\n"
        "            \"Landroid/hardware/biometrics/face/SensorProps;\",\n"
        "            \">;\"\n"
        "        }\n"
        "    .end annotation\n\n"
        "    invoke-virtual {p1}, Landroid/hardware/face/FaceSensorConfigurations;->hasSensorConfigurations()Z\n\n"
        "    move-result v0\n\n"
        "    if-eqz v0, :cond_ret_virtual\n\n"
        "    const-string/jumbo v0, \"virtual\"\n\n"
        "    invoke-virtual {p1, v0}, Landroid/hardware/face/FaceSensorConfigurations;->getSensorNameNotForInstance(Ljava/lang/String;)Ljava/lang/String;\n\n"
        "    move-result-object v1\n\n"
        "    if-eqz v1, :cond_try_first\n\n"
        "    invoke-virtual {p1, v1}, Landroid/hardware/face/FaceSensorConfigurations;->getSensorPropForInstance(Ljava/lang/String;)[Landroid/hardware/biometrics/face/SensorProps;\n\n"
        "    move-result-object v2\n\n"
        "    if-eqz v2, :cond_try_first\n\n"
        "    array-length v3, v2\n\n"
        "    if-lez v3, :cond_try_first\n\n"
        "    new-instance v3, Landroid/util/Pair;\n\n"
        "    invoke-direct {v3, v1, v2}, Landroid/util/Pair;-><init>(Ljava/lang/Object;Ljava/lang/Object;)V\n\n"
        "    return-object v3\n\n"
        "    :cond_try_first\n"
        "    invoke-virtual {p1}, Landroid/hardware/face/FaceSensorConfigurations;->getSensorInstance()Ljava/lang/String;\n\n"
        "    move-result-object v1\n\n"
        "    if-eqz v1, :cond_ret_virtual\n\n"
        "    invoke-virtual {v0, v1}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z\n\n"
        "    move-result v2\n\n"
        "    if-nez v2, :cond_ret_virtual\n\n"
        "    invoke-virtual {p1, v1}, Landroid/hardware/face/FaceSensorConfigurations;->getSensorPropForInstance(Ljava/lang/String;)[Landroid/hardware/biometrics/face/SensorProps;\n\n"
        "    move-result-object v2\n\n"
        "    if-eqz v2, :cond_ret_virtual\n\n"
        "    array-length v3, v2\n\n"
        "    if-lez v3, :cond_ret_virtual\n\n"
        "    new-instance v3, Landroid/util/Pair;\n\n"
        "    invoke-direct {v3, v1, v2}, Landroid/util/Pair;-><init>(Ljava/lang/Object;Ljava/lang/Object;)V\n\n"
        "    return-object v3\n\n"
        "    :cond_ret_virtual\n"
        "    new-instance v1, Landroid/util/Pair;\n\n"
        "    const-string/jumbo v0, \"virtual\"\n\n"
        "    invoke-static {}, Lcom/pipa/face/PipaFaceHal;->getSensorPropsArray()[Landroid/hardware/biometrics/face/SensorProps;\n\n"
        "    move-result-object v2\n\n"
        "    invoke-direct {v1, v0, v2}, Landroid/util/Pair;-><init>(Ljava/lang/Object;Ljava/lang/Object;)V\n\n"
        "    return-object v1"
    )
    replace_method(
        fsw,
        "filterAvailableHalInstances(Landroid/hardware/face/FaceSensorConfigurations;)Landroid/util/Pair;",
        new_filter_hal,
    )
    fsw_txt = fsw.read_text(encoding="utf-8")

    old_fsw_gp = (
        "    invoke-virtual {p1}, Landroid/hardware/face/FaceSensorConfigurations;->getResetLockoutRequiresChallenge()Z\n\n"
        "    move-result v3\n\n"
        "    .line 708\n"
        "    invoke-interface {v2, v1, v3}, Lcom/android/server/biometrics/sensors/face/FaceService$FaceProviderFunction;->getFaceProvider(Landroid/util/Pair;Z)Lcom/android/server/biometrics/sensors/face/aidl/FaceProvider;"
    )
    new_fsw_gp = (
        "    invoke-virtual {p1}, Landroid/hardware/face/FaceSensorConfigurations;->getResetLockoutRequiresChallenge()Z\n\n"
        "    move-result v3\n\n"
        "    const-string/jumbo v4, \"virtual\"\n\n"
        "    iget-object v5, v1, Landroid/util/Pair;->first:Ljava/lang/Object;\n\n"
        "    invoke-virtual {v4, v5}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z\n\n"
        "    move-result v4\n\n"
        "    if-eqz v4, :cond_pipa_keep_reset\n\n"
        "    const/4 v3, 0x0\n\n"
        "    :cond_pipa_keep_reset\n"
        "    .line 708\n"
        "    invoke-interface {v2, v1, v3}, Lcom/android/server/biometrics/sensors/face/FaceService$FaceProviderFunction;->getFaceProvider(Landroid/util/Pair;Z)Lcom/android/server/biometrics/sensors/face/aidl/FaceProvider;"
    )
    if ":cond_pipa_keep_reset" not in fsw_txt:
        if old_fsw_gp not in fsw_txt:
            raise RuntimeError("FaceServiceWrapper.getProviders resetLockout anchor not found")
        fsw_txt = fsw_txt.replace(old_fsw_gp, new_fsw_gp, 1)

    old_fsw_reg = (
        "    invoke-virtual {p1}, Landroid/hardware/face/FaceSensorConfigurations;->hasSensorConfigurations()Z\n\n"
        "    move-result v0\n\n"
        "    if-nez v0, :cond_0\n\n"
        "    .line 696\n"
        "    const-string v0, \"FaceService\"\n\n"
        "    const-string v1, \"No face sensors to register.\""
    )
    new_fsw_reg = (
        "    invoke-virtual {p1}, Landroid/hardware/face/FaceSensorConfigurations;->hasSensorConfigurations()Z\n\n"
        "    move-result v0\n\n"
        "    goto :cond_0\n\n"
        "    .line 696\n"
        "    const-string v0, \"FaceService\"\n\n"
        "    const-string v1, \"No face sensors to register.\""
    )
    if old_fsw_reg in fsw_txt:
        fsw_txt = fsw_txt.replace(old_fsw_reg, new_fsw_reg, 1)
    elif "goto :cond_0\n\n    .line 696" not in fsw_txt:
        raise RuntimeError("FaceServiceWrapper.registerAuthenticators guard not found")
    fsw.write_text(fsw_txt, encoding="utf-8", newline="\n")
    print("  [Smali] FaceService$FaceServiceWrapper.smali :: wired virtual PipaFaceHal props + registerAuthenticators")

    fsvc = s / "smali" / "com" / "android" / "server" / "biometrics" / "sensors" / "face" / "FaceService.smali"
    fsvc_txt = fsvc.read_text(encoding="utf-8")
    old_fsvc_raw = (
        "    invoke-static {v1}, Landroid/hardware/face/FaceSensorConfigurations;->getIFace(Ljava/lang/String;)Landroid/hardware/biometrics/face/IFace;\n\n"
        "    move-result-object v2\n\n"
        "    .line 895\n"
        "    .local v2, \"face\":Landroid/hardware/biometrics/face/IFace;\n"
        "    const/4 v3, 0x0\n\n"
        "    const-string v4, \"FaceService\"\n\n"
        "    if-nez v2, :cond_0"
    )
    old_fsvc_v1 = (
        "    invoke-static {v1}, Landroid/hardware/face/FaceSensorConfigurations;->getIFace(Ljava/lang/String;)Landroid/hardware/biometrics/face/IFace;\n\n"
        "    move-result-object v2\n\n"
        "    if-nez v2, :cond_pipa_fsvc_ok\n\n"
        "    const-string/jumbo v0, \"virtual\"\n\n"
        "    invoke-virtual {v0, p1}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z\n\n"
        "    move-result v0\n\n"
        "    if-eqz v0, :cond_pipa_fsvc_ok\n\n"
        "    invoke-virtual {p0}, Lcom/android/server/SystemService;->getContext()Landroid/content/Context;\n\n"
        "    move-result-object v0\n\n"
        "    invoke-static {v0}, Lcom/pipa/face/PipaFaceHal;->getInstance(Landroid/content/Context;)Lcom/pipa/face/PipaFaceHal;\n\n"
        "    move-result-object v2\n\n"
        "    :cond_pipa_fsvc_ok\n"
        "    .line 895\n"
        "    .local v2, \"face\":Landroid/hardware/biometrics/face/IFace;\n"
        "    const/4 v3, 0x0\n\n"
        "    const-string v4, \"FaceService\"\n\n"
        "    if-nez v2, :cond_0"
    )
    new_fsvc = (
        "    const-string/jumbo v0, \"virtual\"\n\n"
        "    invoke-virtual {v0, p1}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z\n\n"
        "    move-result v0\n\n"
        "    if-eqz v0, :cond_pipa_fsvc_orig\n\n"
        "    invoke-virtual {p0}, Lcom/android/server/SystemService;->getContext()Landroid/content/Context;\n\n"
        "    move-result-object v0\n\n"
        "    invoke-static {v0}, Lcom/pipa/face/PipaFaceHal;->getInstance(Landroid/content/Context;)Lcom/pipa/face/PipaFaceHal;\n\n"
        "    move-result-object v2\n\n"
        "    goto :cond_pipa_fsvc_ok\n\n"
        "    :cond_pipa_fsvc_orig\n"
        "    invoke-static {v1}, Landroid/hardware/face/FaceSensorConfigurations;->getIFace(Ljava/lang/String;)Landroid/hardware/biometrics/face/IFace;\n\n"
        "    move-result-object v2\n\n"
        "    :cond_pipa_fsvc_ok\n"
        "    .line 895\n"
        "    .local v2, \"face\":Landroid/hardware/biometrics/face/IFace;\n"
        "    const/4 v3, 0x0\n\n"
        "    const-string v4, \"FaceService\"\n\n"
        "    if-nez v2, :cond_0"
    )
    if ":cond_pipa_fsvc_orig" not in fsvc_txt:
        if old_fsvc_v1 in fsvc_txt:
            fsvc_txt = fsvc_txt.replace(old_fsvc_v1, new_fsvc, 1)
        elif old_fsvc_raw in fsvc_txt:
            fsvc_txt = fsvc_txt.replace(old_fsvc_raw, new_fsvc, 1)
        else:
            raise RuntimeError("FaceService.lambda$new$2 anchor not found")
        fsvc.write_text(fsvc_txt, encoding="utf-8", newline="\n")
        print("  [Smali] FaceService.smali :: bound virtual PipaFaceHal")

    fprov = s / "smali" / "com" / "android" / "server" / "biometrics" / "sensors" / "face" / "aidl" / "FaceProvider.smali"
    fprov_txt = fprov.read_text(encoding="utf-8")
    old_fp_hal_raw = (
        "    invoke-static {v0}, Landroid/hardware/face/FaceSensorConfigurations;->getIFace(Ljava/lang/String;)Landroid/hardware/biometrics/face/IFace;\n\n"
        "    move-result-object v0\n\n"
        "    iput-object v0, p0, Lcom/android/server/biometrics/sensors/face/aidl/FaceProvider;->mDaemon:Landroid/hardware/biometrics/face/IFace;"
    )
    old_fp_hal_v1 = (
        "    invoke-static {v0}, Landroid/hardware/face/FaceSensorConfigurations;->getIFace(Ljava/lang/String;)Landroid/hardware/biometrics/face/IFace;\n\n"
        "    move-result-object v0\n\n"
        "    if-nez v0, :cond_pipa_fp_ok\n\n"
        "    const-string/jumbo v2, \"virtual\"\n\n"
        "    iget-object v3, p0, Lcom/android/server/biometrics/sensors/face/aidl/FaceProvider;->mHalInstanceNameCurrent:Ljava/lang/String;\n\n"
        "    invoke-virtual {v2, v3}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z\n\n"
        "    move-result v2\n\n"
        "    if-eqz v2, :cond_pipa_fp_ok\n\n"
        "    iget-object v0, p0, Lcom/android/server/biometrics/sensors/face/aidl/FaceProvider;->mContext:Landroid/content/Context;\n\n"
        "    invoke-static {v0}, Lcom/pipa/face/PipaFaceHal;->getInstance(Landroid/content/Context;)Lcom/pipa/face/PipaFaceHal;\n\n"
        "    move-result-object v0\n\n"
        "    :cond_pipa_fp_ok\n"
        "    iput-object v0, p0, Lcom/android/server/biometrics/sensors/face/aidl/FaceProvider;->mDaemon:Landroid/hardware/biometrics/face/IFace;"
    )
    new_fp_hal = (
        "    const-string/jumbo v2, \"virtual\"\n\n"
        "    iget-object v3, p0, Lcom/android/server/biometrics/sensors/face/aidl/FaceProvider;->mHalInstanceNameCurrent:Ljava/lang/String;\n\n"
        "    invoke-virtual {v2, v3}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z\n\n"
        "    move-result v2\n\n"
        "    if-eqz v2, :cond_pipa_fp_orig\n\n"
        "    iget-object v0, p0, Lcom/android/server/biometrics/sensors/face/aidl/FaceProvider;->mContext:Landroid/content/Context;\n\n"
        "    invoke-static {v0}, Lcom/pipa/face/PipaFaceHal;->getInstance(Landroid/content/Context;)Lcom/pipa/face/PipaFaceHal;\n\n"
        "    move-result-object v0\n\n"
        "    goto :cond_pipa_fp_ok\n\n"
        "    :cond_pipa_fp_orig\n"
        "    invoke-static {v0}, Landroid/hardware/face/FaceSensorConfigurations;->getIFace(Ljava/lang/String;)Landroid/hardware/biometrics/face/IFace;\n\n"
        "    move-result-object v0\n\n"
        "    :cond_pipa_fp_ok\n"
        "    iput-object v0, p0, Lcom/android/server/biometrics/sensors/face/aidl/FaceProvider;->mDaemon:Landroid/hardware/biometrics/face/IFace;"
    )
    if ":cond_pipa_fp_orig" not in fprov_txt:
        if old_fp_hal_v1 in fprov_txt:
            fprov_txt = fprov_txt.replace(old_fp_hal_v1, new_fp_hal, 1)
        elif old_fp_hal_raw in fprov_txt:
            fprov_txt = fprov_txt.replace(old_fp_hal_raw, new_fp_hal, 1)
        else:
            raise RuntimeError("FaceProvider.getHalInstance anchor not found")
        fprov_txt = fprov_txt  # continue to hasHalInstance check below

    old_fp_has = (
        ".method hasHalInstance()Z\n"
        "    .locals 3\n\n"
        "    .line 322\n"
        "    iget-boolean v0, p0, Lcom/android/server/biometrics/sensors/face/aidl/FaceProvider;->mTestHalEnabled:Z\n\n"
        "    const/4 v1, 0x1\n\n"
        "    if-eqz v0, :cond_0\n\n"
        "    .line 323\n"
        "    return v1\n\n"
        "    .line 325\n"
        "    :cond_0"
    )
    new_fp_has = (
        ".method hasHalInstance()Z\n"
        "    .locals 3\n\n"
        "    .line 322\n"
        "    iget-boolean v0, p0, Lcom/android/server/biometrics/sensors/face/aidl/FaceProvider;->mTestHalEnabled:Z\n\n"
        "    const/4 v1, 0x1\n\n"
        "    if-eqz v0, :cond_pipa_chk_virt\n\n"
        "    .line 323\n"
        "    return v1\n\n"
        "    :cond_pipa_chk_virt\n"
        "    const-string/jumbo v0, \"virtual\"\n\n"
        "    iget-object v2, p0, Lcom/android/server/biometrics/sensors/face/aidl/FaceProvider;->mHalInstanceName:Ljava/lang/String;\n\n"
        "    invoke-virtual {v0, v2}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z\n\n"
        "    move-result v0\n\n"
        "    if-eqz v0, :cond_0\n\n"
        "    return v1\n\n"
        "    .line 325\n"
        "    :cond_0"
    )
    if ":cond_pipa_chk_virt" not in fprov_txt:
        if old_fp_has not in fprov_txt:
            raise RuntimeError("FaceProvider.hasHalInstance anchor not found")
        fprov_txt = fprov_txt.replace(old_fp_has, new_fp_has, 1)
    fprov.write_text(fprov_txt, encoding="utf-8", newline="\n")
    print("  [Smali] FaceProvider.smali :: wired PipaFaceHal getHalInstance + hasHalInstance")

    sens = s / "smali" / "com" / "android" / "server" / "biometrics" / "sensors" / "face" / "aidl" / "Sensor.smali"
    sens_txt = sens.read_text(encoding="utf-8")
    old_ext = (
        "    invoke-interface {v1}, Landroid/hardware/biometrics/face/IFace;->asBinder()Landroid/os/IBinder;\n\n"
        "    move-result-object v2\n\n"
        "    invoke-interface {v2}, Landroid/os/IBinder;->getExtension()Landroid/os/IBinder;\n\n"
        "    move-result-object v2"
    )
    new_ext = (
        "    instance-of v2, v1, Lcom/pipa/face/PipaFaceHal;\n\n"
        "    if-eqz v2, :cond_pipa_ext_remote\n\n"
        "    move-object v2, v1\n\n"
        "    check-cast v2, Lcom/pipa/face/PipaFaceHal;\n\n"
        "    sget-object v3, Lcom/android/server/biometrics/sensors/face/aidl/Sensor;->mVivoFaceService:Lcom/android/server/biometrics/sensors/face/IVivoFaceService;\n\n"
        "    if-eqz v3, :cond_pipa_ext_nosvc\n\n"
        "    invoke-virtual {v2, v3}, Lcom/pipa/face/PipaFaceHal;->setVivoFaceService(Lcom/android/server/biometrics/sensors/face/IVivoFaceService;)V\n\n"
        "    :cond_pipa_ext_nosvc\n"
        "    invoke-virtual {v2}, Lcom/pipa/face/PipaFaceHal;->getSessionExtBinder()Landroid/os/IBinder;\n\n"
        "    move-result-object v2\n\n"
        "    goto :cond_pipa_ext_done\n\n"
        "    :cond_pipa_ext_remote\n"
        "    invoke-interface {v1}, Landroid/hardware/biometrics/face/IFace;->asBinder()Landroid/os/IBinder;\n\n"
        "    move-result-object v2\n\n"
        "    invoke-interface {v2}, Landroid/os/IBinder;->getExtension()Landroid/os/IBinder;\n\n"
        "    move-result-object v2\n\n"
        "    :cond_pipa_ext_done"
    )
    if ":cond_pipa_ext_done" not in sens_txt:
        if old_ext not in sens_txt:
            raise RuntimeError("Sensor.initISessionExt anchor not found")
        sens_txt = sens_txt.replace(old_ext, new_ext, 1)

    old_hw = (
        ".method public isHardwareDetected(Ljava/lang/String;)Z\n"
        "    .locals 3\n"
        "    .param p1, \"halInstanceName\"    # Ljava/lang/String;\n\n"
        "    .line 389\n"
        "    iget-boolean v0, p0, Lcom/android/server/biometrics/sensors/face/aidl/Sensor;->mTestHalEnabled:Z\n\n"
        "    const/4 v1, 0x1\n\n"
        "    if-eqz v0, :cond_0\n\n"
        "    .line 390\n"
        "    return v1\n\n"
        "    .line 392\n"
        "    :cond_0"
    )
    new_hw = (
        ".method public isHardwareDetected(Ljava/lang/String;)Z\n"
        "    .locals 3\n"
        "    .param p1, \"halInstanceName\"    # Ljava/lang/String;\n\n"
        "    .line 389\n"
        "    iget-boolean v0, p0, Lcom/android/server/biometrics/sensors/face/aidl/Sensor;->mTestHalEnabled:Z\n\n"
        "    const/4 v1, 0x1\n\n"
        "    if-eqz v0, :cond_pipa_hw_virt\n\n"
        "    .line 390\n"
        "    return v1\n\n"
        "    :cond_pipa_hw_virt\n"
        "    const-string/jumbo v0, \"virtual\"\n\n"
        "    invoke-virtual {v0, p1}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z\n\n"
        "    move-result v0\n\n"
        "    if-eqz v0, :cond_0\n\n"
        "    return v1\n\n"
        "    .line 392\n"
        "    :cond_0"
    )
    if ":cond_pipa_hw_virt" not in sens_txt:
        if old_hw not in sens_txt:
            raise RuntimeError("Sensor.isHardwareDetected anchor not found")
        sens_txt = sens_txt.replace(old_hw, new_hw, 1)

    old_svf = (
        "    invoke-interface {v0, p1, v1}, Lcom/android/server/biometrics/sensors/face/IVivoFaceService;->setLockoutResetDispatcher(ILcom/android/server/biometrics/sensors/LockoutResetDispatcher;)V\n\n"
        "    .line 539\n"
        "    return-void"
    )
    new_svf = (
        "    invoke-interface {v0, p1, v1}, Lcom/android/server/biometrics/sensors/face/IVivoFaceService;->setLockoutResetDispatcher(ILcom/android/server/biometrics/sensors/LockoutResetDispatcher;)V\n\n"
        "    iget-object v0, p0, Lcom/android/server/biometrics/sensors/face/aidl/Sensor;->mContext:Landroid/content/Context;\n\n"
        "    if-eqz v0, :cond_pipa_skip_set_vivosvc\n\n"
        "    invoke-static {v0}, Lcom/pipa/face/PipaFaceHal;->getInstance(Landroid/content/Context;)Lcom/pipa/face/PipaFaceHal;\n\n"
        "    move-result-object v0\n\n"
        "    invoke-virtual {v0, p2}, Lcom/pipa/face/PipaFaceHal;->setVivoFaceService(Lcom/android/server/biometrics/sensors/face/IVivoFaceService;)V\n\n"
        "    :cond_pipa_skip_set_vivosvc\n"
        "    .line 539\n"
        "    return-void"
    )
    if ":cond_pipa_skip_set_vivosvc" not in sens_txt:
        if old_svf not in sens_txt:
            raise RuntimeError("Sensor.scheduleSetVivoFaceService anchor not found")
        sens_txt = sens_txt.replace(old_svf, new_svf, 1)

    sens.write_text(sens_txt, encoding="utf-8", newline="\n")
    print("  [Smali] Sensor.smali :: wired PipaFaceHal ISessionExt, isHardwareDetected, VivoFaceService")

    # 8. VivoLightImplImpl.smali: emit AOSP 0xffLLLLLL linear ARGB so pipa's lights.kona.so
    #    (non-Xiaomi manufacturer branch) maps 0..255 linearly to hw 15..4095 without 12-bit byte wrapping.
    vli = (
        SMALI_ROOT
        / "vivo-services"
        / "smali"
        / "com"
        / "android"
        / "server"
        / "lights"
        / "VivoLightImplImpl.smali"
    )
    replace_method(
        vli,
        "setHardwareBrightness(IFI)V",
        """    .locals 9
    .param p1, "display"    # I
    .param p2, "bright"    # F
    .param p3, "brightnessMode"    # I

    .line 18
    const/4 v0, 0x0

    cmpg-float v1, p2, v0

    if-gtz v1, :cond_pipa_pos

    const/4 v4, 0x0

    goto :goto_pipa_set

    :cond_pipa_pos
    move v2, p2

    const/high16 v1, 0x3f800000    # 1.0f

    cmpl-float v3, v2, v1

    if-lez v3, :cond_pipa_ok

    move v2, v1

    :cond_pipa_ok
    const/high16 v1, 0x437f0000    # 255.0f

    mul-float/2addr v1, v2

    invoke-static {v1}, Ljava/lang/Math;->round(F)I

    move-result v1

    and-int/lit16 v1, v1, 0xff

    const/high16 v2, -0x1000000

    shl-int/lit8 v4, v1, 0x10

    or-int/2addr v4, v2

    shl-int/lit8 v2, v1, 0x8

    or-int/2addr v4, v2

    or-int/2addr v4, v1

    :goto_pipa_set
    :try_start_0
    iget-object v3, p0, Lcom/android/server/lights/VivoLightImplImpl;->mLightImpl:Lcom/android/server/lights/LightsService$LightImpl;

    const/4 v5, 0x0

    const/4 v6, 0x0

    const/4 v7, 0x0

    move v8, p3

    invoke-virtual/range {v3 .. v8}, Lcom/android/server/lights/LightsService$LightImpl;->setLightLocked(IIIII)V
    :try_end_0
    .catch Ljava/lang/Exception; {:try_start_0 .. :try_end_0} :catch_0

    goto :goto_pipa_done

    :catch_0
    move-exception v0

    const-string v1, "VivoLightsService"

    const-string v2, "Failed setLightLocked."

    invoke-static {v1, v2}, Lvivo/util/VSlog;->w(Ljava/lang/String;Ljava/lang/String;)I

    :goto_pipa_done
    return-void""",
    )

    # 9. LocalDisplayAdapter$BacklightAdapter.smali: bypass donor Vivo Pad 3 algo2LcmFloatForId
    #    remapping (which compresses minimum up to ~11%) and pass linear [0..1] backlight through.
    lda = (
        SMALI_ROOT
        / "services"
        / "smali_classes2"
        / "com"
        / "android"
        / "server"
        / "display"
        / "LocalDisplayAdapter$BacklightAdapter.smali"
    )
    lda_txt = lda.read_text(encoding="utf-8")
    old_lda = (
        "    const/4 v7, 0x1\n\n"
        "    if-nez v0, :cond_0\n\n"
        "    .line 2790\n"
        "    iget-boolean v0, p0, Lcom/android/server/display/LocalDisplayAdapter$BacklightAdapter;->mIsPrimaryPhysicalDisplay:Z"
    )
    new_lda = (
        "    const/4 v7, 0x1\n\n"
        "    # pipa-brightness: bypass donor algo2LcmFloatForId\n"
        "    goto :cond_0\n\n"
        "    .line 2790\n"
        "    iget-boolean v0, p0, Lcom/android/server/display/LocalDisplayAdapter$BacklightAdapter;->mIsPrimaryPhysicalDisplay:Z"
    )
    if "# pipa-brightness: bypass donor algo2LcmFloatForId" not in lda_txt:
        if old_lda not in lda_txt:
            raise RuntimeError("LocalDisplayAdapter$BacklightAdapter algo2LcmFloatForId anchor not found")
        lda_txt = lda_txt.replace(old_lda, new_lda, 1)
        lda.write_text(lda_txt, encoding="utf-8", newline="\n")
    print("  [Smali] LocalDisplayAdapter$BacklightAdapter.smali :: bypassed algo2LcmFloatForId")

    # 10. DisplayPowerController.smali:
    #     (a) When state == null in saveBrightnessInfo, stateMin must default to 0.0f instead of 1.0f.
    #     (b) Call saveBrightnessInfo after animateScreenBrightnessImpl so mCachedBrightnessInfo stays synced.
    dpc = (
        SMALI_ROOT
        / "services"
        / "smali_classes2"
        / "com"
        / "android"
        / "server"
        / "display"
        / "DisplayPowerController.smali"
    )
    dpc_txt = dpc.read_text(encoding="utf-8")
    old_dpc_min = (
        "    if-eqz p3, :cond_1\n\n"
        "    invoke-virtual {p3}, Lcom/android/server/display/DisplayBrightnessState;->getMinBrightness()F\n\n"
        "    move-result v1\n\n"
        "    :cond_1\n"
        "    nop"
    )
    new_dpc_min = (
        "    if-eqz p3, :cond_pipa_min_zero\n\n"
        "    invoke-virtual {p3}, Lcom/android/server/display/DisplayBrightnessState;->getMinBrightness()F\n\n"
        "    move-result v1\n\n"
        "    goto :goto_pipa_min_done\n\n"
        "    :cond_pipa_min_zero\n"
        "    const/4 v1, 0x0\n\n"
        "    :goto_pipa_min_done\n"
        "    nop"
    )
    if ":cond_pipa_min_zero" not in dpc_txt:
        if old_dpc_min not in dpc_txt:
            raise RuntimeError("DisplayPowerController.saveBrightnessInfo stateMin anchor not found")
        dpc_txt = dpc_txt.replace(old_dpc_min, new_dpc_min, 1)

    old_dpc_save = (
        "    invoke-interface {v2, v15, v5, v4, v0}, Lcom/android/server/display/IVivoDisplayPowerController;->animateScreenBrightnessImpl(IFLcom/android/server/display/DisplayPowerState;Z)V\n\n"
        "    .line 2313"
    )
    new_dpc_save = (
        "    invoke-interface {v2, v15, v5, v4, v0}, Lcom/android/server/display/IVivoDisplayPowerController;->animateScreenBrightnessImpl(IFLcom/android/server/display/DisplayPowerState;Z)V\n\n"
        "    # pipa-brightness: sync mCachedBrightnessInfo on vivo animate branch\n"
        "    invoke-virtual {v1}, Lcom/android/server/display/DisplayPowerController;->getScreenBrightnessSetting()F\n\n"
        "    move-result v2\n\n"
        "    invoke-direct {v1, v2, v5, v14}, Lcom/android/server/display/DisplayPowerController;->saveBrightnessInfo(FFLcom/android/server/display/DisplayBrightnessState;)Z\n\n"
        "    .line 2313"
    )
    if "# pipa-brightness: sync mCachedBrightnessInfo" not in dpc_txt:
        if old_dpc_save not in dpc_txt:
            raise RuntimeError("DisplayPowerController.updatePowerStateInternal animateScreenBrightnessImpl anchor not found")
        dpc_txt = dpc_txt.replace(old_dpc_save, new_dpc_save, 1)

    dpc.write_text(dpc_txt, encoding="utf-8", newline="\n")
    print("  [Smali] DisplayPowerController.smali :: fixed stateMin default & saveBrightnessInfo sync")

    # 11. PowerManagerService.smali: default DT2W ON + initDefaultTapGestures + ITouchFeature bridge
    pms = s / "smali_classes3" / "com" / "android" / "server" / "power" / "PowerManagerService.smali"
    pms_txt = pms.read_text(encoding="utf-8")
    pms_txt = pms_txt.replace(
        ".field private static final DEFAULT_DOUBLE_TAP_TO_WAKE:I = 0x0",
        ".field private static final DEFAULT_DOUBLE_TAP_TO_WAKE:I = 0x1",
        1,
    )
    old_pms_init = (
        "    iget-object v1, p0, Lcom/android/server/power/PowerManagerService;->mVivoPowerManagerService:Lcom/android/server/power/IVivoPowerManagerService;\n\n"
        "    invoke-interface {v1}, Lcom/android/server/power/IVivoPowerManagerService;->updateSettingsLocked()V"
    )
    new_pms_init = (
        "    # pipa-dt2w: init default DT2W/DT2S once\n"
        "    iget-object v1, p0, Lcom/android/server/power/PowerManagerService;->mContext:Landroid/content/Context;\n\n"
        "    invoke-static {v1}, Lcom/pipa/hal/PipaHalBridge;->initDefaultTapGestures(Landroid/content/Context;)V\n\n"
        "    iget-object v1, p0, Lcom/android/server/power/PowerManagerService;->mVivoPowerManagerService:Lcom/android/server/power/IVivoPowerManagerService;\n\n"
        "    invoke-interface {v1}, Lcom/android/server/power/IVivoPowerManagerService;->updateSettingsLocked()V"
    )
    if "# pipa-dt2w: init default" not in pms_txt:
        if old_pms_init not in pms_txt:
            raise RuntimeError("PowerManagerService.updateSettingsLocked init anchor not found")
        pms_txt = pms_txt.replace(old_pms_init, new_pms_init, 1)
    elif "PipaDolbyBridge;->initPermissions" in pms_txt:
        pms_txt = pms_txt.replace(
            "\n\n    invoke-static {v1}, Lcom/pipa/hal/PipaDolbyBridge;->initPermissions(Landroid/content/Context;)V",
            "",
        )

    old_pms_dt2w = (
        "    iget-object v1, p0, Lcom/android/server/power/PowerManagerService;->mNativeWrapper:Lcom/android/server/power/PowerManagerService$NativeWrapper;\n\n"
        "    iget-boolean v3, p0, Lcom/android/server/power/PowerManagerService;->mDoubleTapWakeEnabled:Z\n\n"
        "    invoke-virtual {v1, v4, v3}, Lcom/android/server/power/PowerManagerService$NativeWrapper;->nativeSetPowerMode(IZ)Z"
    )
    new_pms_dt2w = (
        "    iget-object v1, p0, Lcom/android/server/power/PowerManagerService;->mNativeWrapper:Lcom/android/server/power/PowerManagerService$NativeWrapper;\n\n"
        "    iget-boolean v3, p0, Lcom/android/server/power/PowerManagerService;->mDoubleTapWakeEnabled:Z\n\n"
        "    invoke-virtual {v1, v4, v3}, Lcom/android/server/power/PowerManagerService$NativeWrapper;->nativeSetPowerMode(IZ)Z\n\n"
        "    invoke-static {v3}, Lcom/pipa/hal/PipaHalBridge;->setDoubleTapWake(Z)V"
    )
    if "PipaHalBridge;->setDoubleTapWake(Z)V" not in pms_txt:
        if old_pms_dt2w not in pms_txt:
            raise RuntimeError("PowerManagerService.nativeSetPowerMode DT2W anchor not found")
        pms_txt = pms_txt.replace(old_pms_dt2w, new_pms_dt2w, 1)
    pms.write_text(pms_txt, encoding="utf-8", newline="\n")
    print("  [Smali] PowerManagerService.smali :: wired PipaHalBridge DT2W + defaults")

    # 12. BatteryService.smali: enforce smart_charge_upper_value via IMiCharge.setInputSuspendState
    bs_txt = bs.read_text(encoding="utf-8")
    old_bs_pv = (
        "    .local v3, \"dischargeDuration\":J\n"
        "    iget-object v0, v1, Lcom/android/server/BatteryService;->mHealthInfo:Landroid/hardware/health/HealthInfo;\n\n"
        "    iget v0, v0, Landroid/hardware/health/HealthInfo;->batteryStatus:I"
    )
    new_bs_pv = (
        "    .local v3, \"dischargeDuration\":J\n"
        "    # pipa-charge: enforce smart_charge_upper_value via IMiCharge\n"
        "    iget-object v0, v1, Lcom/android/server/BatteryService;->mContext:Landroid/content/Context;\n\n"
        "    iget-object v6, v1, Lcom/android/server/BatteryService;->mHealthInfo:Landroid/hardware/health/HealthInfo;\n\n"
        "    iget v6, v6, Landroid/hardware/health/HealthInfo;->batteryLevel:I\n\n"
        "    iget v7, v1, Lcom/android/server/BatteryService;->mPlugType:I\n\n"
        "    invoke-static {v0, v6, v7}, Lcom/pipa/hal/PipaHalBridge;->updateChargeLimit(Landroid/content/Context;II)V\n\n"
        "    iget-object v0, v1, Lcom/android/server/BatteryService;->mHealthInfo:Landroid/hardware/health/HealthInfo;\n\n"
        "    iget v0, v0, Landroid/hardware/health/HealthInfo;->batteryStatus:I"
    )
    if "PipaHalBridge;->updateChargeLimit" not in bs_txt:
        if old_bs_pv not in bs_txt:
            raise RuntimeError("BatteryService.processValuesLocked anchor not found")
        bs.write_text(bs_txt.replace(old_bs_pv, new_bs_pv, 1), encoding="utf-8", newline="\n")
    print("  [Smali] BatteryService.smali :: wired PipaHalBridge.updateChargeLimit")

    # 13. TouchScreenService.smali: bridge SetNativeGesturesSwitchState bit 8 (0x100 = bbk_smart_wakeup) -> ITouchFeature DT2W
    tss = v / "smali_classes2" / "com" / "vivo" / "services" / "touchscreen" / "TouchScreenService.smali"
    tss_txt = tss.read_text(encoding="utf-8")
    old_tss = (
        "    iput p1, p0, Lcom/vivo/services/touchscreen/TouchScreenService;->mGesturesSettingSave:I\n\n"
        "    .line 1978\n"
        "    return-void"
    )
    old_tss_bit0 = (
        "    iput p1, p0, Lcom/vivo/services/touchscreen/TouchScreenService;->mGesturesSettingSave:I\n\n"
        "    and-int/lit8 v0, p1, 0x1\n\n"
    )
    new_tss_bit8 = (
        "    iput p1, p0, Lcom/vivo/services/touchscreen/TouchScreenService;->mGesturesSettingSave:I\n\n"
        "    and-int/lit16 v0, p1, 0x100\n\n"
    )
    new_tss = (
        new_tss_bit8
        + "    if-eqz v0, :cond_pipa_dt2w_off\n\n"
        "    const/4 v0, 0x1\n\n"
        "    goto :goto_pipa_dt2w_set\n\n"
        "    :cond_pipa_dt2w_off\n"
        "    const/4 v0, 0x0\n\n"
        "    :goto_pipa_dt2w_set\n"
        "    invoke-static {v0}, Lcom/pipa/hal/PipaHalBridge;->setDoubleTapWake(Z)V\n\n"
        "    .line 1978\n"
        "    return-void"
    )
    if old_tss_bit0 in tss_txt:
        tss.write_text(tss_txt.replace(old_tss_bit0, new_tss_bit8, 1), encoding="utf-8", newline="\n")
    elif ":cond_pipa_dt2w_off" not in tss_txt:
        if old_tss not in tss_txt:
            raise RuntimeError("TouchScreenService.SetNativeGesturesSwitchState anchor not found")
        tss.write_text(tss_txt.replace(old_tss, new_tss, 1), encoding="utf-8", newline="\n")
    print("  [Smali] TouchScreenService.smali :: bridged SetNativeGesturesSwitchState (0x100) -> ITouchFeature DT2W")

    # 14. ThreeFingerGesture.smali: guard startServiceAsUser & pilferPointersFromMonitor against system_server crash/reboot
    tfg = v / "smali" / "com" / "android" / "server" / "policy" / "motion" / "ThreeFingerGesture.smali"
    tfg_txt = tfg.read_text(encoding="utf-8")
    old_tfg1 = (
        "    sget-object v0, Landroid/os/UserHandle;->CURRENT:Landroid/os/UserHandle;\n\n"
        "    invoke-virtual {p1, v1, v0}, Landroid/content/Context;->startServiceAsUser(Landroid/content/Intent;Landroid/os/UserHandle;)Landroid/content/ComponentName;\n\n"
        "    .line 891\n"
        "    return-void"
    )
    new_tfg1 = (
        "    :try_start_pipa_ss1\n"
        "    sget-object v0, Landroid/os/UserHandle;->CURRENT:Landroid/os/UserHandle;\n\n"
        "    invoke-virtual {p1, v1, v0}, Landroid/content/Context;->startServiceAsUser(Landroid/content/Intent;Landroid/os/UserHandle;)Landroid/content/ComponentName;\n"
        "    :try_end_pipa_ss1\n"
        "    .catch Ljava/lang/Throwable; {:try_start_pipa_ss1 .. :try_end_pipa_ss1} :catch_pipa_ss1\n\n"
        "    goto :goto_pipa_ss1\n\n"
        "    :catch_pipa_ss1\n"
        "    move-exception v0\n\n"
        "    const-string v1, \"ThreeFingerGesture\"\n\n"
        "    const-string v2, \"startSmartShot failed\"\n\n"
        "    invoke-static {v1, v2, v0}, Lcom/vivo/common/utils/VLog;->w(Ljava/lang/String;Ljava/lang/String;Ljava/lang/Throwable;)I\n\n"
        "    :goto_pipa_ss1\n"
        "    .line 891\n"
        "    return-void"
    )
    if ":try_start_pipa_ss1" not in tfg_txt:
        if old_tfg1 not in tfg_txt:
            raise RuntimeError("ThreeFingerGesture.startSmartShot(3) anchor not found")
        tfg_txt = tfg_txt.replace(old_tfg1, new_tfg1, 1)

    old_tfg2 = (
        "    sget-object v2, Landroid/os/UserHandle;->CURRENT:Landroid/os/UserHandle;\n\n"
        "    invoke-virtual {p1, v0, v2}, Landroid/content/Context;->startServiceAsUser(Landroid/content/Intent;Landroid/os/UserHandle;)Landroid/content/ComponentName;\n\n"
        "    .line 915\n"
        "    return-void"
    )
    new_tfg2 = (
        "    :try_start_pipa_ss2\n"
        "    sget-object v2, Landroid/os/UserHandle;->CURRENT:Landroid/os/UserHandle;\n\n"
        "    invoke-virtual {p1, v0, v2}, Landroid/content/Context;->startServiceAsUser(Landroid/content/Intent;Landroid/os/UserHandle;)Landroid/content/ComponentName;\n"
        "    :try_end_pipa_ss2\n"
        "    .catch Ljava/lang/Throwable; {:try_start_pipa_ss2 .. :try_end_pipa_ss2} :catch_pipa_ss2\n\n"
        "    goto :goto_pipa_ss2\n\n"
        "    :catch_pipa_ss2\n"
        "    move-exception v0\n\n"
        "    const-string v1, \"ThreeFingerGesture\"\n\n"
        "    const-string v2, \"startSmartShot(5) failed\"\n\n"
        "    invoke-static {v1, v2, v0}, Lcom/vivo/common/utils/VLog;->w(Ljava/lang/String;Ljava/lang/String;Ljava/lang/Throwable;)I\n\n"
        "    :goto_pipa_ss2\n"
        "    .line 915\n"
        "    return-void"
    )
    if ":try_start_pipa_ss2" not in tfg_txt:
        if old_tfg2 not in tfg_txt:
            raise RuntimeError("ThreeFingerGesture.startSmartShot(5) anchor not found")
        tfg_txt = tfg_txt.replace(old_tfg2, new_tfg2, 1)

    old_tfg_pilf = "    invoke-virtual {v1, v2}, Lcom/android/server/input/InputManagerInternal;->pilferPointersFromMonitor(Landroid/os/IBinder;)V"
    new_tfg_pilf = (
        "    :try_start_pipa_pilf\n"
        "    invoke-virtual {v1, v2}, Lcom/android/server/input/InputManagerInternal;->pilferPointersFromMonitor(Landroid/os/IBinder;)V\n"
        "    :try_end_pipa_pilf\n"
        "    .catch Ljava/lang/Throwable; {:try_start_pipa_pilf .. :try_end_pipa_pilf} :catch_pipa_pilf\n\n"
        "    goto :goto_1\n\n"
        "    :catch_pipa_pilf\n"
        "    move-exception v1"
    )
    if ":try_start_pipa_pilf" not in tfg_txt:
        if old_tfg_pilf not in tfg_txt:
            raise RuntimeError("ThreeFingerGesture.pilferPointersFromMonitor anchor not found")
        tfg_txt = tfg_txt.replace(old_tfg_pilf, new_tfg_pilf, 1)
    tfg.write_text(tfg_txt, encoding="utf-8", newline="\n")
    print("  [Smali] ThreeFingerGesture.smali :: guarded SmartShot start & pilferPointers")

    # 15. WindowManagerService.smali: prevent 3-finger SmartShot requestTouchFromGestureOrMonitor
    # from calling InputManagerService.transferTouchGesture -> libinputflinger.so SIGABRT
    wms = s / "smali_classes3" / "com" / "android" / "server" / "wm" / "WindowManagerService.smali"
    replace_method(
        wms,
        "requestTouchFromGestureOrMonitor(Landroid/view/IWindow;Landroid/os/IBinder;)Z",
        (
            "    .locals 2\n"
            "    .param p1, \"window\"    # Landroid/view/IWindow;\n"
            "    .param p2, \"sourceInputChannelToken\"    # Landroid/os/IBinder;\n\n"
            "    const/4 v0, 0x0\n\n"
            "    iput-boolean v0, p0, Lcom/android/server/wm/WindowManagerService;->inputTransferTouch:Z\n\n"
            "    iget-object v1, p0, Lcom/android/server/wm/WindowManagerService;->mPolicy:Lcom/android/server/policy/WindowManagerPolicy;\n\n"
            "    if-eqz v1, :cond_ret_false\n\n"
            "    invoke-interface {v1}, Lcom/android/server/policy/IVivoPhoneWindowManager$IVivoPhoneWindowManagerExport;->resetThreeFingerGesture()V\n\n"
            "    :cond_ret_false\n"
            "    return v0"
        ),
    )

    # 16. NotificationManagerService.smali: strip old LunarisDolby NotificationListener injection (dropped for PipaDolby)
    nms = s / "smali_classes2" / "com" / "android" / "server" / "notification" / "NotificationManagerService.smali"
    nms_txt = nms.read_text(encoding="utf-8")
    old_nms = (
        "    :cond_0\n"
        "    nop\n\n"
        "    .line 1017\n"
        "    .end local v1    # \"i\":I\n"
        "    invoke-virtual {p0, p1}, Lcom/android/server/notification/NotificationManagerService;->allowDndPackages(I)V"
    )
    new_nms = (
        "    :cond_0\n"
        "    nop\n\n"
        "    # pipa-dolby: allow DolbyNotificationListener on initial boot\n"
        "    new-instance v2, Landroid/content/ComponentName;\n\n"
        "    const-string v0, \"org.lunaris.dolby\"\n\n"
        "    const-string v1, \"org.lunaris.dolby.service.DolbyNotificationListener\"\n\n"
        "    invoke-direct {v2, v0, v1}, Landroid/content/ComponentName;-><init>(Ljava/lang/String;Ljava/lang/String;)V\n\n"
        "    invoke-direct {p0, p1, v2}, Lcom/android/server/notification/NotificationManagerService;->allowNotificationListener(ILandroid/content/ComponentName;)V\n\n"
        "    .line 1017\n"
        "    .end local v1    # \"i\":I\n"
        "    invoke-virtual {p0, p1}, Lcom/android/server/notification/NotificationManagerService;->allowDndPackages(I)V"
    )
    if new_nms in nms_txt:
        nms_txt = nms_txt.replace(new_nms, old_nms, 1)
        nms.write_text(nms_txt, encoding="utf-8", newline="\n")
        print("  [Smali] NotificationManagerService.smali :: removed Lunaris NotificationListener grant")

    # 17. VivoAudioServiceExtension.smali: keep +10 index step per key press on STREAM_MUSIC when MAX_STREAM_VOLUME[3] >= 100
    vase = s / "smali" / "com" / "android" / "server" / "audio" / "VivoAudioServiceExtension.smali"
    replace_method(
        vase,
        "getIndexStepForDeltaVol(IILjava/lang/String;)I",
        (
            "    .locals 2\n"
            "    .param p1, \"stepAosp\"    # I\n"
            "    .param p2, \"streamType\"    # I\n"
            "    .param p3, \"callingPackage\"    # Ljava/lang/String;\n\n"
            "    # pipa-vol: 10-step button increments (15 presses 0-150) while preserving 150-step slider\n"
            "    invoke-virtual {p0, p2}, Lcom/android/server/audio/VivoAudioServiceExtension;->isDeltaVolumeStreamsSupported(I)Z\n\n"
            "    move-result v0\n\n"
            "    if-nez v0, :cond_check_deny\n\n"
            "    const/4 v0, 0x3\n\n"
            "    if-ne p2, v0, :cond_0\n\n"
            "    sget-object v1, Lcom/android/server/audio/AudioService;->MAX_STREAM_VOLUME:[I\n\n"
            "    aget v0, v1, v0\n\n"
            "    const/16 v1, 0x64\n\n"
            "    if-lt v0, v1, :cond_0\n\n"
            "    :cond_check_deny\n"
            "    invoke-direct {p0, p3}, Lcom/android/server/audio/VivoAudioServiceExtension;->isDeniedPkgForCustomFeatures(Ljava/lang/String;)Z\n\n"
            "    move-result v0\n\n"
            "    if-nez v0, :cond_0\n\n"
            "    const/16 v0, 0x64\n\n"
            "    goto :goto_0\n\n"
            "    :cond_0\n"
            "    move v0, p1\n\n"
            "    :goto_0\n"
            "    return v0"
        ),
    )

    # 18. PipaHalBridge.smali: clear any stale stay_on_while_plugged_in=2 & ensure 144Hz mode default once (pipa_p2_defaults_v1)
    phb = s / "smali" / "com" / "pipa" / "hal" / "PipaHalBridge.smali"
    phb_txt = phb.read_text(encoding="utf-8")
    old_phb = (
        "    :cond_p1_done\n"
        "    const-string v2, \"bbk_smart_wakeup\""
    )
    new_phb = (
        "    :cond_p1_done\n"
        "    const-string v2, \"pipa_p2_defaults_v1\"\n\n"
        "    const/4 v3, 0x0\n\n"
        "    invoke-static {v1, v2, v3}, Landroid/provider/Settings$Global;->getInt(Landroid/content/ContentResolver;Ljava/lang/String;I)I\n\n"
        "    move-result v4\n\n"
        "    if-nez v4, :cond_p2_done\n\n"
        "    const-string/jumbo v4, \"stay_on_while_plugged_in\"\n\n"
        "    invoke-static {v1, v4, v3}, Landroid/provider/Settings$Global;->putInt(Landroid/content/ContentResolver;Ljava/lang/String;I)Z\n\n"
        "    const-string/jumbo v4, \"vivo_screen_refresh_rate_mode\"\n\n"
        "    const/4 v3, -0x1\n\n"
        "    invoke-static {v1, v4, v3}, Landroid/provider/Settings$Global;->getInt(Landroid/content/ContentResolver;Ljava/lang/String;I)I\n\n"
        "    move-result v3\n\n"
        "    if-gez v3, :cond_p2_rr_ok\n\n"
        "    const/16 v3, 0x90\n\n"
        "    invoke-static {v1, v4, v3}, Landroid/provider/Settings$Global;->putInt(Landroid/content/ContentResolver;Ljava/lang/String;I)Z\n\n"
        "    :cond_p2_rr_ok\n"
        "    invoke-static {v1, v2, v0}, Landroid/provider/Settings$Global;->putInt(Landroid/content/ContentResolver;Ljava/lang/String;I)Z\n\n"
        "    :cond_p2_done\n"
        "    const-string v2, \"bbk_smart_wakeup\""
    )
    if ":cond_p2_done" not in phb_txt:
        if old_phb not in phb_txt:
            raise RuntimeError("PipaHalBridge.smali :cond_p1_done anchor not found")
        phb.write_text(phb_txt.replace(old_phb, new_phb, 1), encoding="utf-8", newline="\n")
        print("  [Smali] PipaHalBridge.smali :: added pipa_p2_defaults_v1 (stay_on=0, 144Hz seed)")
    else:
        print("  [Smali] PipaHalBridge.smali :: pipa_p2_defaults_v1 already present")

    # 19. AnyMotionDetector.smali: cap Doze stationary-motion wakelock & stale timeout to 10s/15s instead of 30s/120s
    amd = s / "smali" / "com" / "android" / "server" / "AnyMotionDetector.smali"
    amd_txt = amd.read_text(encoding="utf-8")
    amd_changed = False
    for old_s, new_s in (
        (".field private static final STALE_MEASUREMENT_TIMEOUT_MILLIS:I = 0x1d4c0", ".field private static final STALE_MEASUREMENT_TIMEOUT_MILLIS:I = 0x3a98"),
        ("const-wide/32 v8, 0x1d4c0", "const-wide/32 v8, 0x3a98"),
        (".field private static final WAKELOCK_TIMEOUT_MILLIS:J = 0x7530L", ".field private static final WAKELOCK_TIMEOUT_MILLIS:J = 0x2710L"),
        ("const-wide/16 v4, 0x7530", "const-wide/16 v4, 0x2710"),
    ):
        if old_s in amd_txt:
            amd_txt = amd_txt.replace(old_s, new_s)
            amd_changed = True
        elif new_s not in amd_txt:
            raise RuntimeError(f"AnyMotionDetector.smali anchor not found: {old_s}")
    if amd_changed:
        amd.write_text(amd_txt, encoding="utf-8", newline="\n")
        print("  [Smali] AnyMotionDetector.smali :: capped Doze motion wakelock to 10s / 15s")
    else:
        print("  [Smali] AnyMotionDetector.smali :: already capped")

    # 20. Enable vivo.software.nightmode across VivoCommonService, VivoUiModeMgrServiceImpl, VivoAmsImpl, and VivoMultiWindowFeature
    vs = SMALI_ROOT / "vivo-services"
    vcs = vs / "smali" / "com" / "vivo" / "services" / "common" / "VivoCommonService.smali"
    vcs_txt = vcs.read_text(encoding="utf-8")
    if '"vivo.software.nightmode"' not in vcs_txt:
        old_vcs = (
            '    const-string/jumbo v4, "vivo.software.hawkeye"\n\n'
            '    invoke-virtual {v4, v3}, Ljava/lang/Object;->equals(Ljava/lang/Object;)Z\n\n'
            '    move-result v4\n\n'
            '    if-eqz v4, :cond_pipa_feat_next\n\n'
            '    :cond_pipa_feat_true'
        )
        new_vcs = (
            '    const-string/jumbo v4, "vivo.software.hawkeye"\n\n'
            '    invoke-virtual {v4, v3}, Ljava/lang/Object;->equals(Ljava/lang/Object;)Z\n\n'
            '    move-result v4\n\n'
            '    if-nez v4, :cond_pipa_feat_true\n\n'
            '    const-string/jumbo v4, "vivo.software.nightmode"\n\n'
            '    invoke-virtual {v4, v3}, Ljava/lang/Object;->equals(Ljava/lang/Object;)Z\n\n'
            '    move-result v4\n\n'
            '    if-eqz v4, :cond_pipa_feat_next\n\n'
            '    :cond_pipa_feat_true'
        )
        if old_vcs not in vcs_txt:
            raise RuntimeError("VivoCommonService.smali hawkeye anchor not found")
        vcs.write_text(vcs_txt.replace(old_vcs, new_vcs, 1), encoding="utf-8", newline="\n")
        print("  [Smali] VivoCommonService.smali :: enabled vivo.software.nightmode")
    else:
        print("  [Smali] VivoCommonService.smali :: vivo.software.nightmode already enabled")

    vum = vs / "smali" / "com" / "android" / "server" / "VivoUiModeMgrServiceImpl.smali"
    vum_txt = vum.read_text(encoding="utf-8")
    old_vum = (
        '    const-string/jumbo v1, "vivo.software.nightmode"\n\n'
        '    invoke-static {v1}, Landroid/util/FtFeature;->isFeatureSupport(Ljava/lang/String;)Z\n\n'
        '    move-result v1'
    )
    new_vum = (
        '    const-string/jumbo v1, "vivo.software.nightmode"\n\n'
        '    const/4 v1, 0x1'
    )
    if old_vum in vum_txt:
        vum.write_text(vum_txt.replace(old_vum, new_vum, 1), encoding="utf-8", newline="\n")
        print("  [Smali] VivoUiModeMgrServiceImpl.smali :: forced isSupportVivoNightMode gate true")

    vams = vs / "smali" / "com" / "android" / "server" / "am" / "VivoAmsImpl.smali"
    vams_txt = vams.read_text(encoding="utf-8")
    old_vams = (
        '    invoke-static {}, Lvivo/app/nightmode/NightModeController;->getInstance()Lvivo/app/nightmode/NightModeController;\n\n'
        '    move-result-object v0\n\n'
        '    invoke-virtual {v0}, Lvivo/app/nightmode/NightModeController;->isSupportVivoNightMode()Z\n\n'
        '    move-result v0'
    )
    new_vams = (
        '    const/4 v0, 0x1'
    )
    if old_vams in vams_txt:
        vams.write_text(vams_txt.replace(old_vams, new_vams, 1), encoding="utf-8", newline="\n")
        print("  [Smali] VivoAmsImpl.smali :: always populate addVivoNightModeInfo in getVivoCoreSettings")

    vmwf = vs / "smali" / "com" / "android" / "server" / "wm" / "VivoMultiWindowFeature.smali"
    vmwf_txt = vmwf.read_text(encoding="utf-8")
    old_vmwf = (
        '    const-string/jumbo v0, "vivo.software.nightmode"\n\n'
        '    invoke-static {v0}, Landroid/util/FtFeature;->isFeatureSupport(Ljava/lang/String;)Z\n\n'
        '    move-result v0'
    )
    new_vmwf = (
        '    const-string/jumbo v0, "vivo.software.nightmode"\n\n'
        '    const/4 v0, 0x1'
    )
    if old_vmwf in vmwf_txt:
        vmwf.write_text(vmwf_txt.replace(old_vmwf, new_vmwf, 1), encoding="utf-8", newline="\n")
        print("  [Smali] VivoMultiWindowFeature.smali :: enabled IS_VIVO_SUPPORT_NIGHTMODE_PROPERTY")

    rebuild_framework_jar("services.jar")
    rebuild_framework_jar("vivo-services.jar")
    print("Done patching and rebuilding OriginOS 6 framework JARs!")


if __name__ == "__main__":
    main()
