#!/usr/bin/env python3
"""Universal Xiaomi/Android ROM unpacker for Windows.

Supports:
- OTA recovery .zip / payload.bin (via payload-dumper-go)
- Fastboot .tgz / .tar.gz / .zip / .7z (via 7za)
- Brotli .new.dat.br + .transfer.list (pure-Python brotli + sdat2img)
- Android sparse .img (0xED26FF3A -> raw .img)
- Android dynamic super.img (LpMetadata 0x616C4467 -> logical .img partitions)
- Optional EROFS extraction (--unpack-erofs) and boot/vendor_boot unpacking (--unpack-boot)
"""

import argparse
import os
import shutil
import struct
import subprocess
import sys
from pathlib import Path
import brotli

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
SEVEN_ZIP = TOOLS / "bin" / "7za.exe"
PAYLOAD_DUMPER = TOOLS / "bin" / "payload-dumper-go.exe"
EXTRACT_EROFS = TOOLS / "erofs" / "extract.erofs.exe"
MAGISKBOOT = TOOLS / "bin" / "magiskboot.exe"

SPARSE_MAGIC = 0xED26FF3A
LP_GEOMETRY_MAGIC = 0x616C4467
LP_HEADER_MAGIC = 0x414C5030


def run_cmd(cmd: list[str], cwd: Path | None = None) -> None:
    print("  >", " ".join(str(c) for c in cmd))
    res = subprocess.run([str(c) for c in cmd], cwd=str(cwd) if cwd else None)
    if res.returncode != 0:
        raise RuntimeError(f"Command failed ({res.returncode}): {cmd}")


def is_sparse_image(path: Path) -> bool:
    if not path.is_file() or path.stat().st_size < 28:
        return False
    with open(path, "rb") as f:
        magic, = struct.unpack("<I", f.read(4))
    return magic == SPARSE_MAGIC


def simg2img(sparse_paths: list[Path], out_raw: Path) -> None:
    print(f"  [simg2img] Converting {[p.name for p in sparse_paths]} -> {out_raw.name}")
    with open(out_raw, "wb") as out:
        for sp in sparse_paths:
            with open(sp, "rb") as f:
                hdr = f.read(28)
                magic, maj, min_v, fhdr_sz, chdr_sz, blksz, total_blks, total_chunks, _ = struct.unpack(
                    "<IHHHHIIII", hdr[:28]
                )
                assert magic == SPARSE_MAGIC
                if fhdr_sz > 28:
                    f.seek(fhdr_sz)
                out_offset = 0
                for _ in range(total_chunks):
                    chdr = f.read(chdr_sz)
                    ctype, _, chunk_sz, total_sz = struct.unpack("<HHII", chdr[:12])
                    data_sz = total_sz - chdr_sz
                    byte_len = chunk_sz * blksz
                    out.seek(out_offset)
                    if ctype == 0xCAC1:  # RAW
                        rem = data_sz
                        while rem > 0:
                            buf = f.read(min(rem, 4 * 1024 * 1024))
                            out.write(buf)
                            rem -= len(buf)
                    elif ctype == 0xCAC2:  # FILL
                        fill = f.read(4)
                        if fill == b"\x00\x00\x00\x00":
                            out.seek(out_offset + byte_len - 1)
                            out.write(b"\x00")
                        else:
                            block = fill * (blksz // 4)
                            for _ in range(chunk_sz):
                                out.write(block)
                    elif ctype == 0xCAC3:  # DONT_CARE
                        if out_offset + byte_len > out.tell():
                            out.seek(out_offset + byte_len - 1)
                            out.write(b"\x00")
                    elif ctype == 0xCAC4:  # CRC32
                        f.read(data_sz)
                    out_offset += byte_len


def sdat2img(transfer_list: Path, new_dat: Path, out_img: Path) -> None:
    print(f"  [sdat2img] Converting {new_dat.name} -> {out_img.name}")
    BLKSZ = 4096
    lines = transfer_list.read_text(encoding="utf-8").splitlines()
    idx = 4 if int(lines[0]) >= 2 else 3
    cmds = []
    max_blk = 0
    for line in lines[idx:]:
        parts = line.strip().split()
        if not parts or parts[0] != "new":
            continue
        nums = [int(x) for x in parts[1].split(",")[1:]]
        ranges = [(nums[i], nums[i + 1]) for i in range(0, len(nums), 2)]
        for _, end in ranges:
            max_blk = max(max_blk, end)
        cmds.append(ranges)
    with open(new_dat, "rb") as dat, open(out_img, "wb") as out:
        out.truncate(max_blk * BLKSZ)
        for ranges in cmds:
            for begin, end in ranges:
                out.seek(begin * BLKSZ)
                rem = (end - begin) * BLKSZ
                while rem > 0:
                    buf = dat.read(min(rem, 4 * 1024 * 1024))
                    out.write(buf)
                    rem -= len(buf)


def lpunpack(super_img: Path, out_dir: Path) -> list[Path]:
    with open(super_img, "rb") as f:
        f.seek(0x1000)
        geom = f.read(52)
        gmagic, gsz = struct.unpack_from("<II", geom, 0)
        if gmagic != LP_GEOMETRY_MAGIC:
            return []
        f.seek(0x3000)
        hdr = f.read(256)
        hmagic, _, _, hdr_sz = struct.unpack_from("<IHHI", hdr, 0)
        if hmagic != LP_HEADER_MAGIC:
            return []
        part_off, part_cnt, part_esz = struct.unpack_from("<III", hdr, 80)
        ext_off, ext_cnt, ext_esz = struct.unpack_from("<III", hdr, 92)
        base = 0x3000 + hdr_sz
        f.seek(base + ext_off)
        ext_raw = f.read(ext_cnt * ext_esz)
        extents = [struct.unpack_from("<QIQI", ext_raw, i * ext_esz) for i in range(ext_cnt)]
        f.seek(base + part_off)
        part_raw = f.read(part_cnt * part_esz)

        extracted = []
        for i in range(part_cnt):
            name_b, attrs, first_ext, num_ext, grp_idx = struct.unpack_from("<36sIIII", part_raw, i * part_esz)
            pname = name_b.split(b"\x00", 1)[0].decode("ascii", "replace")
            if num_ext == 0:
                continue
            clean_name = pname[:-2] if pname.endswith(("_a", "_b")) else pname
            dest = out_dir / f"{clean_name}.img"
            print(f"  [lpunpack] Extracting logical partition {pname} -> {dest.name}")
            with open(dest, "wb") as out:
                for e_idx in range(first_ext, first_ext + num_ext):
                    num_sec, ttype, tdata, _ = extents[e_idx]
                    byte_cnt = num_sec * 512
                    if ttype == 0:  # LINEAR
                        f.seek(tdata * 512)
                        rem = byte_cnt
                        while rem > 0:
                            buf = f.read(min(rem, 4 * 1024 * 1024))
                            out.write(buf)
                            rem -= len(buf)
                    else:
                        out.write(b"\x00" * byte_cnt)
            extracted.append(dest)
        return extracted


def normalize_directory(src_dir: Path, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    payloads = list(src_dir.rglob("payload.bin"))
    if payloads:
        run_cmd([str(PAYLOAD_DUMPER), "-o", str(out_dir), str(payloads[0])])
        return

    # Handle .new.dat.br / .new.dat
    for br in src_dir.rglob("*.new.dat.br"):
        dat_path = out_dir / br.name[:-3]
        print(f"  [brotli] Decompressing {br.name}...")
        dec = brotli.Decompressor()
        with open(br, "rb") as fin, open(dat_path, "wb") as fout:
            while chunk := fin.read(4 * 1024 * 1024):
                fout.write(dec.process(chunk))
        tlist = br.with_name(br.name.replace(".new.dat.br", ".transfer.list"))
        part_name = br.name.replace(".new.dat.br", "")
        if tlist.exists():
            sdat2img(tlist, dat_path, out_dir / f"{part_name}.img")
            dat_path.unlink(missing_ok=True)

    # Copy or unsparse .img files
    for img in sorted(src_dir.rglob("*.img")):
        dest = out_dir / img.name
        if is_sparse_image(img):
            simg2img([img], dest)
        elif img.resolve() != dest.resolve():
            shutil.copy2(img, dest)

    # Unpack super.img if present
    super_path = out_dir / "super.img"
    if super_path.exists():
        parts = lpunpack(super_path, out_dir)
        if parts:
            print(f"  [lpunpack] Extracted {len(parts)} logical partitions from super.img")


def main() -> int:
    ap = argparse.ArgumentParser(description="Unpack any Xiaomi/Android ROM package into raw partition images.")
    ap.add_argument("--input", required=True, help="Path to OTA .zip, fastboot .tgz/.zip, payload.bin, or images folder")
    ap.add_argument("--out", required=True, help="Destination directory for normalized raw .img files")
    ap.add_argument("--unpack-erofs", action="store_true", help="Also unpack EROFS partitions into <out>/erofs/<part>")
    ap.add_argument("--unpack-boot", action="store_true", help="Also unpack boot.img and vendor_boot.img")
    args = ap.parse_args()

    inp = Path(args.input).resolve()
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)

    if inp.is_file():
        if inp.name == "payload.bin":
            run_cmd([str(PAYLOAD_DUMPER), "-o", str(out), str(inp)])
        elif inp.suffix.lower() in (".zip", ".tgz", ".gz", ".tar", ".7z"):
            stage = out / "_archive_stage"
            stage.mkdir(parents=True, exist_ok=True)
            run_cmd([str(SEVEN_ZIP), "x", str(inp), f"-o{stage}", "-y"])
            for inner_tar in list(stage.glob("*.tar")):
                run_cmd([str(SEVEN_ZIP), "x", str(inner_tar), f"-o{stage}", "-y"])
                inner_tar.unlink()
            normalize_directory(stage, out)
            shutil.rmtree(stage, ignore_errors=True)
        elif inp.suffix.lower() == ".img":
            if is_sparse_image(inp):
                simg2img([inp], out / inp.name)
            else:
                shutil.copy2(inp, out / inp.name)
            if inp.name == "super.img":
                lpunpack(out / "super.img", out)
    elif inp.is_dir():
        normalize_directory(inp, out)
    else:
        raise FileNotFoundError(f"Input not found: {inp}")

    if args.unpack_erofs:
        def _cyg(pt: Path) -> str:
            return os.path.relpath(pt.resolve(), ROOT.resolve()).replace("\\", "/")

        erofs_out = out / "erofs"
        erofs_out.mkdir(parents=True, exist_ok=True)
        for p in ("system", "system_ext", "product", "mi_ext", "vendor", "odm"):
            img = out / f"{p}.img"
            if img.exists():
                run_cmd([str(EXTRACT_EROFS), "-i", _cyg(img), "-x", "-f", "-T16", "-o", _cyg(erofs_out)], cwd=ROOT)

    if args.unpack_boot:
        for bname, flags in [("boot", []), ("vendor_boot", ["-h"])]:
            bimg = out / f"{bname}.img"
            if bimg.exists():
                bdir = out / f"unpacked_{bname}"
                bdir.mkdir(parents=True, exist_ok=True)
                tmp = bdir / bimg.name
                shutil.copy2(bimg, tmp)
                run_cmd([str(MAGISKBOOT), "unpack", *flags, bimg.name], cwd=bdir)
                tmp.unlink(missing_ok=True)

    print(f"\n[DONE] Normalized raw images ready at: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
