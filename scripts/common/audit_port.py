#!/usr/bin/env python3
"""Pre-flash static auditor for Xiaomi Pad 6 (pipa) HyperOS 3+ ports."""

import argparse
import gzip
import io
import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path
import fdt

ROOT = Path(__file__).resolve().parents[2]
EXTRACT_EROFS = ROOT / "tools" / "erofs" / "extract.erofs.exe"

EROFS_MAGIC = 0xE0F5E1E2
DTBO_MAGIC = 0xD7B7AB1E


def to_cygpath(p: Path) -> str:
    return os.path.relpath(p.resolve(), ROOT.resolve()).replace("\\", "/")


class PortAuditor:
    def __init__(self, port_dir: Path):
        self.port_dir = port_dir
        self.img_dir = port_dir / "images" if (port_dir / "images").is_dir() else port_dir
        self.failures = 0
        self.passes = 0

    def record(self, ok: bool, check: str, detail: str) -> None:
        tag = "PASS" if ok else "FAIL"
        print(f"  [{tag}] {check:42} | {detail}")
        if ok:
            self.passes += 1
        else:
            self.failures += 1

    def check_manifests(self) -> None:
        fb = self.port_dir / "flashall_fastboot.txt"
        fbd = self.port_dir / "flashall_fastbootd.txt"
        if fb.exists() and fbd.exists():
            fb_lines = [l.strip() for l in fb.read_text(encoding="utf-8").splitlines() if l.strip()]
            fbd_lines = [l.strip() for l in fbd.read_text(encoding="utf-8").splitlines() if l.strip()]
            self.record(fb_lines[0] == "codename:pipa" and fbd_lines[0] == "codename:pipa", "Fastboot manifest codename", f"{fb_lines[0]} / {fbd_lines[0]}")
            no_dlkm = not any("dlkm" in x for x in fb_lines + fbd_lines)
            self.record(no_dlkm, "No GKI *_dlkm in flash manifests", "Excluded cleanly")
            missing = [p for p in fb_lines[1:] + fbd_lines[1:] if not (self.img_dir / f"{p}.img").exists()]
            self.record(len(missing) == 0, "All manifest images exist on disk", f"{len(fb_lines) + len(fbd_lines) - 2} images verified" if not missing else f"Missing: {missing}")
        else:
            self.record(False, "Fastboot manifests present", "flashall_fastboot*.txt missing")

    def check_vbmeta(self) -> None:
        for name in ("vbmeta.img", "vbmeta_system.img"):
            p = self.img_dir / name
            if not p.exists():
                self.record(False, f"{name} AVB flags", "Missing")
                continue
            b = p.read_bytes()
            magic_ok = b[:4] == b"AVB0"
            flags, = struct.unpack_from(">I", b, 120)
            self.record(magic_ok and flags == 3, f"{name} AVB disabled (flags=3)", f"magic={b[:4]!r}, flags={flags}")

    def check_boot_and_dtbo(self) -> None:
        boot = self.img_dir / "boot.img"
        if boot.exists():
            with open(boot, "rb") as f:
                hdr = f.read(4096)
                magic = hdr[:8]
                ksize, rsize = struct.unpack_from("<2I", hdr, 8)
                hdr_ver, = struct.unpack_from("<I", hdr, 40)
                kbytes = f.read(ksize)
            self.record(magic == b"ANDROID!" and hdr_ver == 3, "boot.img Header v3", f"kernel={ksize} B, ramdisk={rsize} B")
            st = kbytes.find(b"IKCFG_ST")
            ed = kbytes.find(b"IKCFG_ED", st if st >= 0 else 0)
            if st >= 0 and ed > st:
                cfg = gzip.GzipFile(fileobj=io.BytesIO(kbytes[st + 8 : ed])).read().decode("utf-8", "replace")
                need = ["CONFIG_ARCH_KONA=y", "CONFIG_EROFS_FS=y", "CONFIG_EROFS_FS_ZIP=y", "CONFIG_BPF_SYSCALL=y", "CONFIG_ANDROID_BINDERFS=y"]
                missing_k = [k for k in need if k not in cfg]
                self.record(len(missing_k) == 0, "Kernel 4.19 kona + EROFS + eBPF + BinderFS", "All required CONFIG_* enabled" if not missing_k else f"Missing: {missing_k}")
            else:
                self.record(False, "Kernel embedded IKCONFIG", "IKCFG_ST not found")

        dtbo = self.img_dir / "dtbo.img"
        if dtbo.exists():
            raw = dtbo.read_bytes()
            magic, _, _, ent_sz, ent_cnt, ent_off = struct.unpack_from(">6I", raw, 0)
            e_sz, e_off, _, _ = struct.unpack_from(">4I", raw, ent_off)
            dt = fdt.parse_dtb(raw[e_off : e_off + e_sz])
            model = dt.get_property("model", "/")
            mstr = str(model.data) if model else ""
            self.record(magic == DTBO_MAGIC and "pipa" in mstr.lower(), "dtbo.img targets xiaomi pipa", f"entries={ent_cnt}, model={mstr}")

    def check_erofs_partitions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            for part in ("system", "system_ext", "product", "mi_ext", "vendor", "odm"):
                p = self.img_dir / f"{part}.img"
                if not p.exists():
                    self.record(False, f"{part}.img EROFS superblock", "Missing")
                    continue
                with open(p, "rb") as f:
                    f.seek(1024)
                    magic, = struct.unpack("<I", f.read(4))
                self.record(magic == EROFS_MAGIC, f"{part}.img EROFS magic (0xE0F5E1E2)", hex(magic))
                for attempt in range(4):
                    res = subprocess.run(
                        [str(EXTRACT_EROFS), "-i", to_cygpath(p), "-x", "--only-cfg", "-f", "-s", "-o", to_cygpath(tmp_path)],
                        cwd=str(ROOT),
                        capture_output=True,
                    )
                    if res.returncode == 0:
                        break
                    if res.returncode == 3221225794 and attempt < 3:
                        import time
                        time.sleep(1)
                        continue
                    raise subprocess.CalledProcessError(res.returncode, res.args, res.stdout, res.stderr)

            cfg_dir = tmp_path / "config"
            sys_files = {l.split()[0] for l in (cfg_dir / "system_fs_config").read_text(encoding="utf-8").splitlines() if l.strip()}
            sys_fs_map = {l.split()[0]: l.split(None, 1)[1] for l in (cfg_dir / "system_fs_config").read_text(encoding="utf-8").splitlines() if l.strip()}
            sys_fc_map = {l.split()[0]: l.split()[1] for l in (cfg_dir / "system_file_contexts").read_text(encoding="utf-8").splitlines() if l.strip()}
            sext_files = {l.split()[0] for l in (cfg_dir / "system_ext_fs_config").read_text(encoding="utf-8").splitlines() if l.strip()}
            prod_files = {l.split()[0] for l in (cfg_dir / "product_fs_config").read_text(encoding="utf-8").splitlines() if l.strip()}

            self.record("/init" in sys_fc_map and "init_exec" in sys_fc_map["/init"] and sys_fs_map.get("/init") == "0 2000 0750",
                        "SELinux & perms preserved on /init", f"ctx={sys_fc_map.get('/init')}, fs={sys_fs_map.get('/init')}")
            self.record("/apex" in sys_fc_map and "apex_mnt_dir" in sys_fc_map["/apex"],
                        "SELinux preserved on /apex", f"ctx={sys_fc_map.get('/apex')}")
            self.record("system/system/etc/vintf/compatibility_matrix.5.xml" in sys_files or "/system/etc/vintf/compatibility_matrix.5.xml" in sys_files,
                        "VINTF FCM level 5 matrix in system", "compatibility_matrix.5.xml present")
            self.record("system/system/etc/selinux/mapping/30.0.cil" in sys_files or "/system/etc/selinux/mapping/30.0.cil" in sys_files,
                        "SELinux 30.0.cil mapping in system", "30.0.cil present")
            self.record("system_ext/apex/com.android.vndk.v30.apex" in sext_files or "/apex/com.android.vndk.v30.apex" in sext_files,
                        "VNDK v30 APEX in system_ext", "com.android.vndk.v30.apex present")
            prod_prop_res = subprocess.run(
                [str(ROOT / "tools" / "erofs" / "dump.erofs.exe"), "--cat", "--path=/etc/build.prop", to_cygpath(self.img_dir / "product.img")],
                capture_output=True, text=True, errors="replace",
            )
            ptxt = prod_prop_res.stdout
            is_zui = any(x.endswith("/overlay/PipaZuiHardwareOverlay.apk") for x in prod_files)
            is_origin = any(x.endswith("/overlay/PipaOriginHardwareOverlay.apk") for x in prod_files)
            is_oplus = any(x.endswith("/overlay/PipaOplusHardwareOverlay.apk") for x in prod_files)

            if is_oplus:
                dc_ok = any(x.endswith("/etc/displayconfig/display_id_4630946808805831297.xml") for x in prod_files)
                self.record(dc_ok, "OPlus pipa displayconfig XMLs present", "display_id_*.xml present" if dc_ok else "Missing")
                self.record(is_oplus, "PipaOplusHardwareOverlay RRO present", "PipaOplusHardwareOverlay.apk")

                prod_30 = any(x.endswith("/etc/selinux/mapping/30.0.cil") for x in prod_files)
                has_mi_ext_dir = any(x == "/mi_ext" or x.endswith("/mi_ext") for x in sys_files)
                no_splash_script = (
                    not any(x.endswith("/init.oplus.custom_logo.rc") for x in sext_files)
                    and not any(x.endswith("/do_replace_splash_logo.sh") for x in sext_files)
                )
                self.record(prod_30 and has_mi_ext_dir and no_splash_script,
                            "OPlus product 30.0.cil, /mi_ext, & splash-script removal",
                            f"prod_30={prod_30}, mi_ext={has_mi_ext_dir}, no_splash={no_splash_script}")

                my_props = ["/my_product/build.prop", "/my_stock/build.prop", "/my_manifest/build.prop", "/my_region/build.prop"]
                my_ok = all(any(x == mp or x.endswith(mp) for x in sys_files) for mp in my_props)
                self.record(my_ok, "/my_* partitions merged into system.img", "my_product/stock/manifest/region present" if my_ok else "Missing /my_*")

                has_bpf = any(x.endswith("/system/bin/pipa_netbpfload") for x in sys_files)
                bpf_ctx = sys_fc_map.get("/system/bin/pipa_netbpfload", "")
                self.record(has_bpf and "bpfloader_exec" in bpf_ctx, "4.19 eBPF pipa_netbpfload + SELinux ctx", f"bin={has_bpf}, ctx={bpf_ctx}")

                init_rc_res = subprocess.run(
                    [str(ROOT / "tools" / "erofs" / "dump.erofs.exe"), "--cat", "--path=/system/etc/init/hw/init.rc", to_cygpath(self.img_dir / "system.img")],
                    capture_output=True, text=True, errors="replace",
                )
                is_oplus16 = (
                    "ro.product.build.version.release=16" in ptxt
                    or "ro.build.version.release=16" in ptxt
                    or "exec_start pipa_bpfloader" in init_rc_res.stdout
                )
                if is_oplus16:
                    self.record("exec_start pipa_bpfloader" in init_rc_res.stdout, "init.rc exec_start pipa_bpfloader wired", "Verified" if "exec_start pipa_bpfloader" in init_rc_res.stdout else "Missing exec_start pipa_bpfloader")
                else:
                    casefold_fixed = "wait_for_prop ro.casefolding.adjusted 1" not in init_rc_res.stdout and "setprop ro.casefolding.adjusted 1" in init_rc_res.stdout
                    self.record(casefold_fixed, "init.rc casefolding_remover deadlock fixed", "Non-blocking setprop" if casefold_fixed else "Still blocking or missing")

                def _apex_uncomp(apex_rel_path: str) -> bool:
                    res = subprocess.run(
                        [str(ROOT / "tools" / "erofs" / "dump.erofs.exe"), "--cat", f"--path={apex_rel_path}", to_cygpath(self.img_dir / "system.img")],
                        capture_output=True,
                    )
                    if res.returncode != 0 or not res.stdout:
                        return False
                    import zipfile as _zf
                    with _zf.ZipFile(io.BytesIO(res.stdout)) as _z:
                        hdr = _z.open("apex_payload.img").read(1120)
                        if len(hdr) >= 1110 and struct.unpack_from("<I", hdr, 1024)[0] == 0xE0F5E1E2:
                            return struct.unpack_from("<H", hdr, 1024 + 84)[0] == 0
                        return True

                virt_uncomp = _apex_uncomp("/system/apex/com.android.virt.apex")
                rt_uncomp = _apex_uncomp("/system/apex/com.android.runtime.apex")
                self.record(virt_uncomp and rt_uncomp, "4.19-compatible uncompressed virt.apex & runtime.apex", f"virt_uncomp={virt_uncomp}, rt_uncomp={rt_uncomp}")

                has_lib32 = (
                    any(x.endswith("/system/bin/linker") for x in sys_files)
                    and any(x.endswith("/system/bin/bootstrap/linker") for x in sys_files)
                    and any(x.endswith("/system/lib/bootstrap/libc.so") for x in sys_files)
                )
                self.record(has_lib32, "32-bit vendor HAL linker & /system/lib bridge", "Verified" if has_lib32 else "Missing")

                has_cam = any(x.endswith("/MiuiCamera/MiuiCamera.apk") for x in prod_files)
                has_cam_perm = any(x.endswith("/privapp-permissions-com.android.camera.xml") for x in prod_files)
                has_cam_pub = any(x.endswith("/etc/public.libraries-xiaomi.txt") for x in sext_files)
                self.record(has_cam and has_cam_perm and has_cam_pub, "MiuiCamera + shims + privapp XML present", f"apk={has_cam}, perm={has_cam_perm}, pub={has_cam_pub}")

                has_ksu_apk = any(p.endswith("/KernelSU.apk") for p in prod_files)
                self.record(has_ksu_apk, "KernelSU-Next APK present in product", f"ksu={has_ksu_apk}")

                has_stale_oat = any(x.endswith("/services.odex") or x.endswith("/oplus-services.odex") for x in sys_files)
                self.record(not has_stale_oat, "Stale ART services/oplus-services oat cleared", "Clean" if not has_stale_oat else "Stale ART cache left")

                all_upper = sys_files | sext_files | prod_files
                if is_oplus16:
                    must_remove = [
                        "Drive_del", "Videos_del", "YTMusic_del", "GoogleOne", "GoogleHome", "GoogleFindMyDevice",
                        "YouTube", "Gmail2", "Maps", "Meet", "Photos", "GPay3", "GoogleWallet",
                        "talkback", "OplusCamera", "PipaDolby",
                    ]
                    debloat_label = "Debloat + OplusCamera + PipaDolby excluded"
                else:
                    must_remove = [
                        "Drive_del", "Videos_del", "YTMusic_del", "GoogleOne", "GoogleHome", "GoogleFindMyDevice",
                        "YouTube", "Gmail2", "Maps", "Meet", "Photos", "GPay3", "GoogleWallet",
                        "OTA", "SAUHelper", "UpgradeGuide", "RomUpdate", "DCS", "PipaDolby",
                    ]
                    debloat_label = "Debloat + OTA/DCS + PipaDolby excluded"
                leftover = [app for app in must_remove if any(f"/{app}/" in p or p.endswith(f"/{app}.apk") for p in all_upper)]
                self.record(len(leftover) == 0, debloat_label, "Clean" if not leftover else f"Leftover: {leftover}")

                keep_oplus = ["OppoNote2", "Calculator2", "Clock", "FileManager", "NewSoundRecorder", "OppoWeather2", "OppoGallery2"]
                missing_kept = [app for app in keep_oplus if not any(f"/{app}/" in p for p in sys_files)]
                self.record(len(missing_kept) == 0, "Preinstalled OPlus user apps preserved", "All kept" if not missing_kept else f"Missing: {missing_kept}")

                if is_oplus16:
                    props_ok = (
                        "ro.oplus.display.max_refresh_rate=144" in ptxt
                        and "ro.product.page_size=4096" in ptxt
                    )
                    self.record(props_ok, "OPlus 144Hz + 4K page props", "Verified" if props_ok else "Missing prop(s)")
                else:
                    props_ok = (
                        "ro.oplus.display.max_refresh_rate=144" in ptxt
                        and "ro.product.page_size=4096" in ptxt
                        and "persist.sys.oplus.ota.enable=0" in ptxt
                        and "ro.oplus.dcs.enable=0" in ptxt
                    )
                    self.record(props_ok, "OPlus 144Hz + 4K page + OTA/DCS block props", "Verified" if props_ok else f"Missing prop(s)")
            elif is_origin:
                dc_ok = any(x.endswith("/etc/displayconfig/display_id_4630946808805831297.xml") for x in prod_files)
                self.record(dc_ok, "OriginOS 6 pipa displayconfig XMLs present", "display_id_*.xml present" if dc_ok else "Missing")
                self.record(is_origin, "PipaOriginHardwareOverlay RRO present", "PipaOriginHardwareOverlay.apk")
                has_oem_prop = any(x == "/oem/oem.prop" or x.endswith("/oem/oem.prop") for x in sys_files)
                has_vgc_prop = any(x == "/vgc/vgc.prop" or x.endswith("/vgc/vgc.prop") for x in sys_files)
                self.record(has_oem_prop and has_vgc_prop, "/oem and /vgc merged into system.img", f"oem={has_oem_prop}, vgc={has_vgc_prop}")
                has_stale_oat = any(x.endswith("/services.odex") or x.endswith("/vivo-services.odex") for x in sys_files)
                self.record(not has_stale_oat, "Stale ART services/vivo-services oat cleared", "Clean" if not has_stale_oat else "Stale ART cache left")
                has_ksu_apk = any(p.endswith("/KernelSU.apk") for p in prod_files)
                self.record(has_ksu_apk, "KernelSU-Next APK present in product", f"ksu={has_ksu_apk}")
            elif is_zui:
                dc_ok = any(x.endswith("/etc/displayconfig/display_id_4630946808805831297.xml") for x in prod_files)
                self.record(dc_ok, "ZUI pipa displayconfig XMLs present", "display_id_*.xml present" if dc_ok else "Missing")
                has_zui_rro = any(x.endswith("/overlay/PipaZuiHardwareOverlay.apk") for x in prod_files)
                self.record(has_zui_rro, "PipaZuiHardwareOverlay RRO present", "PipaZuiHardwareOverlay.apk")
                has_cam = any(x.endswith("/MiuiCamera/MiuiCamera.apk") for x in prod_files)
                has_cam_perm = any(x.endswith("/privapp-permissions-com.android.camera.xml") for x in prod_files)
                self.record(has_cam and has_cam_perm, "Shimmed MiuiCamera + privapp XML present", f"apk={has_cam}, perm={has_cam_perm}")
                has_stale_oat = any(x.endswith("/services.odex") or "/boot-framework." in x for x in sys_files)
                self.record(not has_stale_oat, "Stale ART boot-framework / services.odex cleared", "Clean" if not has_stale_oat else "Stale ART cache left")
                zui_bloat = ["Chrome", "Drive", "Gmail2", "Maps", "Meet", "Photos", "Videos", "YouTube", "YTMusic"]
                leftover = [app for app in zui_bloat if any(f"/{app}/" in p or p.endswith(f"/{app}") for p in prod_files)]
                self.record(len(leftover) == 0, "Selected Google media/office apps removed", "Clean" if not leftover else f"Leftover: {leftover}")
                has_pipa_apk = any(p.endswith("/PipaCustomisation.apk") for p in prod_files)
                has_ksu_apk = any(p.endswith("/KernelSU.apk") for p in prod_files)
                has_pipa_perm = any(p.endswith("/privapp-permissions-pipa.xml") for p in prod_files)
                self.record(has_pipa_apk and has_ksu_apk and has_pipa_perm, "PipaCustomisation + KernelSU + privapp XML", f"pipa={has_pipa_apk}, ksu={has_ksu_apk}, perm={has_pipa_perm}")
            else:
                self.record("product/etc/device_features/pipa.xml" in prod_files or "/etc/device_features/pipa.xml" in prod_files,
                            "Device features XML is pipa.xml", "product/etc/device_features/pipa.xml present")
                no_sheng_xml = not any(x.endswith("/sheng.xml") for x in prod_files)
                self.record(no_sheng_xml, "No leftover donor sheng.xml in product", "Clean")
                ov_need = ["AospFrameworkResOverlay.apk", "DevicesAndroidOverlay.apk", "DevicesOverlay.apk", "MiuiFrameworkResOverlay.apk"]
                ov_ok = all(any(x.endswith(f"/overlay/{ov}") for x in prod_files) for ov in ov_need)
                self.record(ov_ok, "All core pipa hardware RRO overlays present", ", ".join(ov_need))

                mi_files = {l.split()[0] for l in (cfg_dir / "mi_ext_fs_config").read_text(encoding="utf-8").splitlines() if l.strip()}
                all_upper = prod_files | mi_files | sext_files | sys_files
                must_remove = ["SmartHome", "MIBrowserGlobal_builtin_before_2021", "GoogleOne_arm64", "MIUIVideoPlayer", "MSA-Global", "AnalyticsCore", "MiuiDaemon"]
                leftover = [app for app in must_remove if any(f"/{app}/" in p or p.endswith(f"/{app}") for p in all_upper)]
                self.record(len(leftover) == 0, "Selected bloat & telemetry removed", "Clean" if not leftover else f"Leftover: {leftover}")

                has_theme = any("/MIUIThemeManagerGlobal" in p for p in prod_files)
                self.record(has_theme, "ThemeManager preserved (Settings Personalization)", "MIUIThemeManagerGlobal present" if has_theme else "MISSING (Personalization breaks!)")

                has_face = any(p.endswith("/app/Biometric/Biometric.apk") for p in prod_files)
                self.record(has_face, "Face Unlock Biometric.apk present in product", "Biometric.apk present" if has_face else "MISSING (Face Unlock breaks!)")

                has_pipa_apk = any(p.endswith("/PipaCustomisation.apk") for p in prod_files)
                has_pipa_rro = any(p.endswith("/PipaSettingsOverlay.apk") for p in prod_files)
                has_pipa_perm = any(p.endswith("/privapp-permissions-pipa.xml") for p in prod_files)
                self.record(has_pipa_apk and has_pipa_rro and has_pipa_perm, "PipaCustomisation + RRO + privapp XML", f"apk={has_pipa_apk}, rro={has_pipa_rro}, perm={has_pipa_perm}")

            if not is_oplus:
                # Verify 144Hz, ZRAM, and Quad Surround build.prop injections in product
                props_ok = (
                    "persist.sys.smartpower.limit.max.refresh.rate=144" in ptxt
                    and "vendor.zram.disable=0" in ptxt
                    and "ro.vendor.audio.surround.headphone.only=false" in ptxt
                )
                self.record(props_ok, "144Hz + ZRAM + Surround props in product", "Verified" if props_ok else "Missing prop(s)")


def main() -> int:
    ap = argparse.ArgumentParser(description="Audit a built Xiaomi Pad 6 (pipa) port ROM directory before flashing.")
    ap.add_argument("--port-dir", required=True, help="Path to port root (e.g., hos3pad6 or work/output_port)")
    args = ap.parse_args()

    pdir = Path(args.port_dir).resolve()
    print(f"=== Auditing Pipa Port Package: {pdir} ===\n")
    aud = PortAuditor(pdir)
    aud.check_manifests()
    aud.check_vbmeta()
    aud.check_boot_and_dtbo()
    aud.check_erofs_partitions()

    print(f"\nSUMMARY: {aud.passes} passed, {aud.failures} failed")
    return 0 if aud.failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
