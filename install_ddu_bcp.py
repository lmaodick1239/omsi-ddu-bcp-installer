#!/usr/bin/env python3
"""
Automated OMSI 2 / openOMSI Installer for DDU_BCP_Remake_V.1

Automates:
  1. Active .bus variant discovery (skips .bak/Copy/broken legacy .bus files)
  2. Automatic timestamped backup & full --rollback support
  3. Read-only permission fixing (NTFS/Windows-extracted packs on Linux)
  4. Texture collision analysis & automatic renaming (O3D + model cfg + osc)
  5. Fonts, GX7767_bcpddu and GX7767_DDUDestination installation
  6. O3D UV-corner rigid transform fitting (DDU & BCP) + normal renormalization
  7. Automatic compound-mesh mount extraction (preserves brackets/handrails)
  8. .bus registration, main script init/frame wiring, elec & hoilun auto-adaptation
  9. model_*.cfg [texttexture] reuse/append, [useTextTexture] renumbering & mesh swap
 10. Sound_*.cfg deduplication, [3d] coordinate sync & WAV copying
 11. Optional emissive RGB tuning & engine login interlock
 12. Built-in post-install static validation
"""

from __future__ import annotations

import argparse
import datetime
import json
import math
import os
import re
import shutil
import stat
import struct
import sys
import zipfile
import zlib
from contextlib import contextmanager
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

DDU_BCP_UNIT_MATLS = {
    "ddu_mon.tga",
    "dduk_mon.tga",
    "octopus.tga",
    "octopus_b.tga",
    "octopus_b_lm.tga",
    "reg.bmp",
}

REQUIRED_HOILUN_VARS = [
    "hoilun_busstop",
    "hoilun_mode",
    "hoilun_timer",
    "NewKailun_dataloaded",
    "NewKailun_dataloading",
    "NewKailun_dataloading_timer",
    "NewKailun_needsearch",
    "NewKailun_return",
    "NewKailun_routeconfirming",
    "NewKailun_routeindex",
    "NewKailun_routeselecting",
]

PACK_TT_NAMES = {
    25: "ddu_txt",
    26: "ddu_small1txt",
    27: "ddu_small2txt",
    28: "bcp_bigprice",
    29: "bcp_smallprice",
    34: "ddu_tap_txt",
    35: "bcp_tap_dark_txt",
    36: "bcp_tap_green_txt",
    37: "bcp_login_txt",
    38: "ddu_login_date",
    39: "ddu_login_time",
    40: "ddu_rt_input",
    41: "bcp_tap_rem_txt",
    42: "bcp_tap_exp_txt",
    43: "ddu_tap_fare_txt",
    44: "ddu_dir_rt_txt",
    45: "ddu_dir_d0_txt",
    46: "ddu_dir_d1_txt",
    47: "ddu_routeselectdect1",
    48: "ddu_routeselectdect2",
    49: "ddu_routeselectdect3",
}

TEXTURE_SUFFIXES = (".tga", ".bmp", ".png", ".jpg", ".dds")


# ---------------------------------------------------------------------------
# Filesystem & Case-Insensitive Path Helpers
# ---------------------------------------------------------------------------

def ensure_writable(path: Path) -> None:
    if path.exists():
        try:
            os.chmod(path, path.stat().st_mode | stat.S_IWUSR)
        except OSError:
            pass


def resolve_ci(root: Path, rel_path: str) -> Optional[Path]:
    """Resolve a Windows-style relative path case-insensitively under root."""
    rel_norm = rel_path.replace("\\", "/").strip()
    direct = root / rel_norm
    if direct.exists():
        return direct
    cur = root
    for part in rel_norm.split("/"):
        if not part or part == ".":
            continue
        if part == "..":
            cur = cur.parent
            continue
        if not cur.is_dir():
            return None
        matches = [p for p in cur.iterdir() if p.name.lower() == part.lower()]
        if not matches:
            return None
        cur = matches[0]
    return cur


def decode_omsi_bytes(data: bytes, default_encoding: str = "cp1252") -> Tuple[str, str]:
    """Decode OMSI text bytes, supporting UTF-16 BE/LE (with or without BOM), UTF-8 BOM, and CP1252."""
    if data.startswith(b"\xfe\xff"):
        return data[2:].decode("utf-16-be", errors="replace"), "utf-16-be-bom"
    if data.startswith(b"\xff\xfe"):
        return data[2:].decode("utf-16-le", errors="replace"), "utf-16-le-bom"
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8", errors="replace"), "utf-8-sig"
    if len(data) >= 2 and len(data) % 2 == 0 and b"\x00" in data[:4096]:
        sample = data[:4096]
        even_nulls = sample[0::2].count(0)
        odd_nulls = sample[1::2].count(0)
        if even_nulls > odd_nulls * 4 and even_nulls > 0:
            return data.decode("utf-16-be", errors="replace"), "utf-16-be"
        if odd_nulls > even_nulls * 4 and odd_nulls > 0:
            return data.decode("utf-16-le", errors="replace"), "utf-16-le"
    return data.decode(default_encoding, errors="replace"), default_encoding


def encode_omsi_text(text: str, encoding: str) -> bytes:
    """Encode OMSI text back using the encoding tag returned by decode_omsi_bytes()."""
    if encoding == "utf-16-be-bom":
        return b"\xfe\xff" + text.encode("utf-16-be")
    if encoding == "utf-16-le-bom":
        return b"\xff\xfe" + text.encode("utf-16-le")
    if encoding == "utf-8-sig":
        return b"\xef\xbb\xbf" + text.encode("utf-8")
    if encoding in ("utf-16-be", "utf-16-le", "utf-8"):
        return text.encode(encoding)
    return text.encode(encoding, errors="replace")


def read_omsi_text(path: Path, default_encoding: str = "cp1252") -> Tuple[str, str]:
    return decode_omsi_bytes(path.read_bytes(), default_encoding=default_encoding)


def read_text_cp1252(path: Path) -> str:
    return read_omsi_text(path)[0]


@contextmanager
def open_package(source: Path):
    """Read selected files in place, including ZIPs with a single enclosing folder."""
    marker = "Vehicle/Model/bcpddu.txt"
    if source.is_dir():
        root = source
        if not (root / marker).is_file():
            matches = [p for p in root.iterdir() if (p / marker).is_file()]
            if len(matches) != 1:
                raise ValueError(f"Select a mod directory containing {marker}.")
            root = matches[0]
        yield root
        return
    with zipfile.ZipFile(source) as archive:
        roots = [n[:-len(marker)] for n in archive.namelist()
                 if n == marker or n.endswith("/" + marker)]
        if len(roots) != 1:
            raise ValueError(f"Expected one {marker} in the mod ZIP.")
        # Detect corrupt assets before any writes. Skip authoring resources.
        prefixes = tuple(roots[0] + part + "/" for part in
                         ("Vehicle", "Fonts", "GX7767Electronics", "GX7767_DDUDestination"))
        for entry in archive.infolist():
            if entry.filename.startswith(prefixes) and not entry.is_dir():
                with archive.open(entry) as stream:
                    while stream.read(1024 * 1024):
                        pass
        yield zipfile.Path(archive, roots[0])


def package_files(directory, suffixes=()):
    """Only direct, portable filenames may become output paths."""
    if not directory.exists():
        return []
    files = []
    for item in directory.iterdir():
        if not item.is_file() or (suffixes and not item.name.lower().endswith(suffixes)):
            continue
        if (item.name in (".", "..") or "/" in item.name or "\\" in item.name
                or ":" in item.name or item.name.endswith((" ", ".")) or Path(item.name).is_reserved()):
            raise ValueError(f"Invalid package filename: {item.name}")
        files.append(item)
    return sorted(files, key=lambda item: item.name)


def shared_textures(mod, bus_dir, model, script, log):
    """Plan shared files at the paths referenced from the bus Texture and Script folders."""
    gx = mod / "GX7767Electronics"
    target = bus_dir.parent / "GX7767Electronics"
    screens = "GX7767_bcpddu"
    destinations = "GX7767_DDUDestination"
    images = package_files(gx / screens, (".bmp", ".tga", ".png"))
    available = {p.name.lower(): p for p in images}
    plan = [(p, target / screens / p.name) for p in images]
    # Some menu screens ship only as *_en.tga. Preserve the script's runtime
    # language switching by providing the base name too, without changing the OSC.
    refs = re.findall(r'(?i)GX7767Electronics[\\/]GX7767_bcpddu[\\/]([^\\/"\s:]+\.(?:tga|bmp|png))',
                      model + "\n" + script)
    for name in sorted(set(refs)):
        dst = target / screens / name
        if name.lower() in available or dst.is_file():
            continue
        alt = available.get((dst.stem + "_en" + dst.suffix).lower())
        if not alt:
            raise ValueError(f"Missing shared display texture: {screens}/{name}")
        log(f"  Using {alt.name} for missing {name}")
        plan.append((alt, dst))

    source = gx / destinations
    if not source.exists():
        source = mod / destinations
    for variant in ("", "Light", "Dark"):
        directory = source / variant if variant else source
        for image in package_files(directory, (".bmp", ".tga", ".png")):
            plan.append((image, target / destinations / variant / image.name))
    if plan:
        log(f"  Shared displays: {len(images)} textures, {len(plan)} files including destinations and fallbacks")
    return plan


# ---------------------------------------------------------------------------
# Backup & Rollback Manager
# ---------------------------------------------------------------------------

class BackupManager:
    def __init__(self, bus_dir: Path, dry_run: bool = False):
        self.bus_dir = bus_dir
        self.dry_run = dry_run
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        self.backup_dir = bus_dir / f"_ddu_bcp_backup_{ts}"
        self.backed_up: Dict[str, str] = {}  # abs_target -> rel_backup
        self.created: Set[str] = set()

    def record_before_write(self, target: Path) -> None:
        abs_str = str(target.resolve())
        if abs_str in self.backed_up or abs_str in self.created:
            return
        if target.exists():
            if not self.dry_run:
                self.backup_dir.mkdir(parents=True, exist_ok=True)
                try:
                    rel = target.resolve().relative_to(self.bus_dir.resolve())
                except ValueError:
                    rel = Path("_external") / str(len(self.backed_up)) / target.name
                dst = self.backup_dir / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(target, dst)
                self.backed_up[abs_str] = str(rel)
            else:
                self.backed_up[abs_str] = "<dry-run>"
        else:
            self.created.add(abs_str)

    def write_bytes(self, target: Path, data: bytes) -> None:
        self.record_before_write(target)
        if self.dry_run:
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        ensure_writable(target.parent)
        ensure_writable(target)
        target.write_bytes(data)

    def copy_file(self, src: Path, dst: Path) -> None:
        self.record_before_write(dst)
        if self.dry_run:
            return
        dst.parent.mkdir(parents=True, exist_ok=True)
        ensure_writable(dst.parent)
        ensure_writable(dst)
        if isinstance(src, zipfile.Path):
            with src.open("rb") as source, dst.open("wb") as output:
                shutil.copyfileobj(source, output)
        else:
            shutil.copy2(src, dst)

    def save_manifest(self) -> Optional[Path]:
        if self.dry_run or (not self.backed_up and not self.created):
            return None
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        manifest = {
            "bus_dir": str(self.bus_dir.resolve()),
            "timestamp": datetime.datetime.now().isoformat(),
            "backed_up": self.backed_up,
            "created": sorted(self.created),
        }
        mp = self.backup_dir / "backup_manifest.json"
        mp.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        return self.backup_dir


def run_rollback(backup_dir: Path, log=print) -> int:
    manifest_path = backup_dir / "backup_manifest.json"
    if not manifest_path.exists():
        log(f"[ERROR] No backup_manifest.json found in {backup_dir}")
        return 1
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    bus = Path(manifest["bus_dir"])
    # Another installation can reuse these files without writing them again.
    # Removing the first bus's files would then break the other bus.
    keep_shared = any(p.parent.parent != bus for p in bus.parent.glob("*/Script/ddu_pos.osc"))
    if keep_shared:
        log("  Keeping shared display assets and fonts for another DDU installation.")

    def preserve(path):
        return keep_shared and (bus.parent / "GX7767Electronics" in path.parents
                                or path.parent.name.lower() == "fonts")

    restored = 0
    removed = 0
    for abs_target, rel_bk in manifest.get("backed_up", {}).items():
        src = backup_dir / rel_bk
        dst = Path(abs_target)
        if src.exists() and not preserve(dst):
            ensure_writable(dst.parent)
            ensure_writable(dst)
            shutil.copy2(src, dst)
            restored += 1
    for abs_target in manifest.get("created", []):
        p = Path(abs_target)
        if p.is_file() and not preserve(p):
            ensure_writable(p)
            p.unlink()
            removed += 1
    log(f"[ROLLBACK] Restored {restored} files, removed {removed} newly created files from {backup_dir}.")
    return 0


# ---------------------------------------------------------------------------
# O3D Binary Parsing, Geometry & Transform Utilities
# ---------------------------------------------------------------------------

def parse_o3d(data: bytes):
    if len(data) < 4 or data[0] != 0x84 or data[1] != 0x19:
        raise ValueError("Invalid O3D magic bytes")
    ver = data[2]
    p = 3
    if ver > 3:
        opts = data[p]
        p += 5
        long_idx = bool(opts & 1)
    else:
        long_idx = False
    header = data[:p]
    verts: List[Tuple[float, ...]] = []
    tris: List[Tuple[int, int, int, int]] = []
    matls: List[Tuple[bytes, str]] = []
    tail = b""
    while p < len(data):
        tag = data[p]
        p += 1
        if tag == 0x17:
            cnt = struct.unpack_from("<I" if ver > 3 else "<H", data, p)[0]
            p += 4 if ver > 3 else 2
            for _ in range(cnt):
                verts.append(struct.unpack_from("<8f", data, p))
                p += 32
        elif tag == 0x49:
            cnt = struct.unpack_from("<I" if ver > 3 else "<H", data, p)[0]
            p += 4 if ver > 3 else 2
            fmt = "<3IH" if long_idx else "<3HH"
            sz = 14 if long_idx else 8
            for _ in range(cnt):
                tris.append(struct.unpack_from(fmt, data, p))
                p += sz
        elif tag == 0x26:
            cnt = struct.unpack_from("<H", data, p)[0]
            p += 2
            for _ in range(cnt):
                mbytes = data[p : p + 44]
                p += 44
                tlen = data[p]
                p += 1
                tname = data[p : p + tlen].decode("latin1")
                p += tlen
                matls.append((mbytes, tname))
        else:
            tail = bytes([tag]) + data[p:]
            break
    return ver, long_idx, header, verts, tris, matls, tail


def serialize_o3d(ver: int, long_idx: bool, header: bytes, verts, tris, matls, tail: bytes) -> bytes:
    out = bytearray(header)
    out.append(0x17)
    out += struct.pack("<I" if ver > 3 else "<H", len(verts))
    for v in verts:
        out += struct.pack("<8f", *v)
    out.append(0x49)
    out += struct.pack("<I" if ver > 3 else "<H", len(tris))
    tfmt = "<3IH" if long_idx else "<3HH"
    for t in tris:
        out += struct.pack(tfmt, *t)
    out.append(0x26)
    out += struct.pack("<H", len(matls))
    for mbytes, tname in matls:
        tb = tname.encode("latin1")
        out += mbytes + bytes([len(tb)]) + tb
    out += tail
    return bytes(out)


def _sub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def _add(a, b): return (a[0] + b[0], a[1] + b[1], a[2] + b[2])
def _dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def _cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
def _norm(a): return math.sqrt(_dot(a, a))
def _unit(a):
    n = _norm(a)
    return (a[0] / n, a[1] / n, a[2] / n) if n > 1e-12 else (0.0, 0.0, 0.0)
def _mat_mul_vec(M, v):
    return tuple(M[r][0] * v[0] + M[r][1] * v[1] + M[r][2] * v[2] for r in range(3))


def extract_screen_corners(o3d_path: Path, candidate_matls: List[str]) -> Optional[Dict[Tuple[int, int], Tuple[float, float, float]]]:
    """Find the 4 UV corners (0,0),(1,0),(0,1),(1,1) of the screen quad in an O3D."""
    _, _, _, verts, tris, matls, _ = parse_o3d(o3d_path.read_bytes())
    cand_lower = [c.lower() for c in candidate_matls]
    target_mi = None
    for c in cand_lower:
        for i, (_, mname) in enumerate(matls):
            if mname.lower() == c:
                target_mi = i
                break
        if target_mi is not None:
            break
    if target_mi is None:
        return None
    vidx = sorted(set(vi for t in tris if t[3] == target_mi for vi in t[:3]))
    if len(vidx) < 4:
        return None
    pts = [verts[i] for i in vidx]
    corners = {}
    for ku, kv in [(0, 0), (1, 0), (0, 1), (1, 1)]:
        best = min(pts, key=lambda v: (v[6] - ku) ** 2 + (v[7] - kv) ** 2)
        corners[(ku, kv)] = (best[0], best[1], best[2])
    # Verify all 4 corners are distinct
    if len(set(corners.values())) < 4:
        return None
    return corners


def compute_rigid_transform(src_c, dst_c, allow_scale: bool = False):
    def quad_frame(c):
        tl, tr, bl, br = c[(0, 0)], c[(1, 0)], c[(0, 1)], c[(1, 1)]
        center = tuple((tl[k] + tr[k] + bl[k] + br[k]) / 4.0 for k in range(3))
        w = (_norm(_sub(tr, tl)) + _norm(_sub(br, bl))) / 2.0
        h = (_norm(_sub(bl, tl)) + _norm(_sub(br, tr))) / 2.0
        ex = _unit(_add(_sub(tr, tl), _sub(br, bl)))
        ey_raw = _add(_sub(bl, tl), _sub(br, tr))
        ez = _unit(_cross(ex, ey_raw))
        ey = _unit(_cross(ez, ex))
        return center, (ex, ey, ez), w, h

    sc, (sx, sy, sz), sw, sh = quad_frame(src_c)
    dc, (dx, dy, dz), dw, dh = quad_frame(dst_c)
    scale_w = dw / sw if sw > 1e-6 else 1.0
    scale_h = dh / sh if sh > 1e-6 else 1.0
    scale = (scale_w + scale_h) / 2.0 if allow_scale else 1.0
    R = [[dx[r] * sx[c] + dy[r] * sy[c] + dz[r] * sz[c] for c in range(3)] for r in range(3)]
    Rs = [[R[r][c] * scale for c in range(3)] for r in range(3)]
    t = _sub(dc, _mat_mul_vec(Rs, sc))
    max_err_mm = max(
        _norm(_sub(_add(_mat_mul_vec(Rs, src_c[k]), t), dst_c[k])) * 1000.0
        for k in [(0, 0), (1, 0), (0, 1), (1, 1)]
    )
    return R, scale, t, dc, (scale_w, scale_h), max_err_mm


def transform_o3d_bytes(
    data: bytes,
    R,
    scale: float,
    t,
    matl_renames: Optional[Dict[str, str]] = None,
    emissive_rgb: Optional[Tuple[float, float, float]] = None,
    emissive_target_matl: Optional[str] = None,
) -> bytes:
    ver, long_idx, header, verts, tris, matls, tail = parse_o3d(data)
    Rs = [[R[r][c] * scale for c in range(3)] for r in range(3)]
    new_verts = []
    for x, y, z, nx, ny, nz, u, v in verts:
        px, py, pz = _add(_mat_mul_vec(Rs, (x, y, z)), t)
        nnx, nny, nnz = _unit(_mat_mul_vec(R, (nx, ny, nz)))
        new_verts.append((px, py, pz, nnx, nny, nnz, u, v))

    new_matls = []
    for mbytes, tname in matls:
        out_name = tname
        if matl_renames and tname.lower() in matl_renames:
            out_name = matl_renames[tname.lower()]
        out_mbytes = bytearray(mbytes)
        if emissive_rgb is not None:
            if emissive_target_matl is None or tname.lower() == emissive_target_matl.lower():
                struct.pack_into("<3f", out_mbytes, 28, *emissive_rgb)
        new_matls.append((bytes(out_mbytes), out_name))

    return serialize_o3d(ver, long_idx, header, new_verts, tris, new_matls, tail)


def extract_mount_o3d_bytes(o3d_path: Path, drop_matls_lower: Set[str]) -> Optional[Tuple[bytes, List[str]]]:
    """Strip DDU/BCP materials from a compound O3D; return mount-only O3D bytes if any triangles remain."""
    ver, long_idx, header, verts, tris, matls, tail = parse_o3d(o3d_path.read_bytes())
    keep_mi = [i for i, (_, m) in enumerate(matls) if m.lower() not in drop_matls_lower]
    if not keep_mi:
        return None
    mi_map = {old: new for new, old in enumerate(keep_mi)}
    new_matls = [matls[i] for i in keep_mi]
    new_tris_raw = [t for t in tris if t[3] in mi_map]
    if not new_tris_raw:
        return None
    used_vi = sorted(set(vi for t in new_tris_raw for vi in t[:3]))
    vi_map = {old: new for new, old in enumerate(used_vi)}
    new_verts = [verts[i] for i in used_vi]
    new_tris = [(vi_map[t[0]], vi_map[t[1]], vi_map[t[2]], mi_map[t[3]]) for t in new_tris_raw]
    return serialize_o3d(ver, long_idx, header, new_verts, new_tris, new_matls, tail), [m for _, m in new_matls]


# ---------------------------------------------------------------------------
# .bus File Inspection & Patching
# ---------------------------------------------------------------------------

def parse_bus_file(bus_path: Path) -> dict:
    txt = read_text_cp1252(bus_path)
    lines = txt.splitlines()
    info = {
        "path": bus_path,
        "name": bus_path.name,
        "model": None,
        "sound": None,
        "sound_ai": None,
        "sections": {},
    }
    i = 0
    while i < len(lines):
        s = lines[i].strip().lower()
        if s in ("[model]", "[sound]", "[sound_ai]") and i + 1 < len(lines):
            info[s[1:-1]] = lines[i + 1].strip()
            i += 2
            continue
        if s in ("[varnamelist]", "[stringvarnamelist]", "[script]", "[constfile]") and i + 1 < len(lines):
            try:
                cnt = int(lines[i + 1].strip())
                items = [lines[j].strip() for j in range(i + 2, min(len(lines), i + 2 + cnt))]
                info["sections"][s] = items
                i += 2 + cnt
                continue
            except ValueError:
                pass
        i += 1
    return info


def discover_active_bus_files(bus_dir: Path, explicit: Optional[List[str]] = None) -> Tuple[List[dict], List[Tuple[str, str]]]:
    active = []
    skipped = []
    candidates = sorted(bus_dir.glob("*.bus"))
    for bp in candidates:
        low = bp.name.lower()
        if explicit:
            if bp.name not in explicit and low not in [e.lower() for e in explicit]:
                continue
        else:
            if "copy" in low or "kopie" in low or "bak" in low:
                skipped.append((bp.name, "backup/copy filename"))
                continue
        info = parse_bus_file(bp)
        missing = []
        if not info["model"] or resolve_ci(bus_dir, info["model"]) is None:
            missing.append(f"model={info['model']}")
        if not info["sound"] or resolve_ci(bus_dir, info["sound"]) is None:
            missing.append(f"sound={info['sound']}")
        scripts = info["sections"].get("[script]", [])
        if not scripts or resolve_ci(bus_dir, scripts[0]) is None:
            missing.append(f"main_script={scripts[0] if scripts else None}")
        if missing and not explicit:
            skipped.append((bp.name, "missing " + ", ".join(missing)))
            continue
        active.append(info)
    return active, skipped


def patch_bus_registration(bus_path: Path, backup: BackupManager) -> List[str]:
    raw, enc = read_omsi_text(bus_path)
    nl = "\r\n" if "\r\n" in raw else "\n"
    lines = raw.splitlines()
    changes = []

    targets = {
        "[varnamelist]": ("script\\ddu_pos_varlist.txt", re.compile(r"(?:^|\\)ddu(?:_pos)?_varlist\.txt$", re.I)),
        "[stringvarnamelist]": ("script\\ddu_pos_stringvarlist.txt", re.compile(r"(?:^|\\)ddu(?:_pos)?_stringvarlist\.txt$", re.I)),
        "[script]": ("script\\ddu_pos.osc", re.compile(r"(?:^|\\)ddu(?:_pos)?\.osc$", re.I)),
        "[constfile]": ("script\\ddu_pos_constfile.txt", re.compile(r"(?:^|\\)ddu(?:_pos)?_constfile\.txt$", re.I)),
    }

    out: List[str] = []
    i = 0
    while i < len(lines):
        s = lines[i].strip().lower()
        if s in targets and i + 1 < len(lines):
            new_entry, pat = targets[s]
            try:
                cnt = int(lines[i + 1].strip())
            except ValueError:
                out.append(lines[i])
                i += 1
                continue
            items = lines[i + 2 : i + 2 + cnt]
            matched_idxs = [idx for idx, it in enumerate(items) if pat.search(it.strip())]
            if matched_idxs:
                # Replace first match, drop any duplicate old ddu entries
                new_items = []
                for idx, it in enumerate(items):
                    if idx == matched_idxs[0]:
                        if it.strip().lower() != new_entry.lower():
                            changes.append(f"{s}: {it.strip()} -> {new_entry}")
                        new_items.append(new_entry)
                    elif idx in matched_idxs[1:]:
                        changes.append(f"{s}: removed duplicate {it.strip()}")
                    else:
                        new_items.append(it)
            else:
                new_items = list(items) + [new_entry]
                changes.append(f"{s}: appended {new_entry}")
            out.append(lines[i])
            out.append(str(len(new_items)))
            out.extend(new_items)
            i += 2 + cnt
        else:
            out.append(lines[i])
            i += 1

    if changes:
        backup.write_bytes(bus_path, encode_omsi_text(nl.join(out) + nl, enc))
    return changes


def patch_main_script(main_path: Path, backup: BackupManager) -> List[str]:
    raw, enc = read_omsi_text(main_path)
    nl = "\r\n" if "\r\n" in raw else "\n"
    changes = []

    def ensure_call(text: str, block_tag: str, call_name: str, legacy_names: Tuple[str, ...] = ()) -> str:
        m = re.search(rf"(?is)(\{{{block_tag}\}})(.*?)(\{{end\}})", text)
        if not m:
            return text
        body = m.group(2)
        all_names = (call_name,) + legacy_names
        pat = re.compile(r"\(M\.L\.(?:" + "|".join(re.escape(n) for n in all_names) + r")\)", re.I)
        hit = pat.search(body)
        if hit:
            if hit.group(0) != f"(M.L.{call_name})":
                new_body = pat.sub(f"(M.L.{call_name})", body, count=1)
                changes.append(f"{{{block_tag}}}: replaced {hit.group(0)} -> (M.L.{call_name})")
                return text[: m.start(2)] + new_body + text[m.end(2) :]
            return text
        new_body = body.rstrip() + f"{nl}\t(M.L.{call_name}){nl}"
        changes.append(f"{{{block_tag}}}: added (M.L.{call_name})")
        return text[: m.start(2)] + new_body + text[m.end(2) :]

    updated = ensure_call(raw, "init", "ddu_init")
    updated = ensure_call(updated, "frame", "ddu_frame", legacy_names=("DDU", "ddu"))
    if changes:
        backup.write_bytes(main_path, encode_omsi_text(updated, enc))
    return changes


def patch_engine_interlock(bus_dir: Path, active_buses: List[dict], backup: BackupManager) -> List[str]:
    patched = []
    seen = set()
    for info in active_buses:
        for sc in info["sections"].get("[script]", []):
            if "engine_b9tl" in sc.lower():
                p = resolve_ci(bus_dir, sc)
                if p and str(p) not in seen:
                    seen.add(str(p))
                    raw, enc = read_omsi_text(p)
                    if "ddu_login" in raw:
                        continue
                    nl = "\r\n" if "\r\n" in raw else "\n"
                    t1 = f"\t\t(L.L.engine_on) ! (L.L.pmon_msg_cantentergear) 0 = (L.L.elec_real_main_sw) && (L.L.elec_busbar_main) && &&{nl}"
                    t2 = f"\t\t\t\t(L.L.pmon_msg_cantentergear) 0 = (L.L.elec_real_main_sw) && (L.L.elec_busbar_main) &&{nl}"
                    if t1 in raw and t2 in raw:
                        new_raw = raw.replace(t1, t1 + f"\t\t(L.L.ddu_login) 1 = &&{nl}", 1)
                        new_raw = new_raw.replace(t2, t2 + f"\t\t\t\t(L.L.ddu_login) 1 = &&{nl}", 1)
                        backup.write_bytes(p, encode_omsi_text(new_raw, enc))
                        patched.append(str(p.relative_to(bus_dir)))
    return patched


# ---------------------------------------------------------------------------
# Model CFG Analysis & Patching
# ---------------------------------------------------------------------------

def split_model_mesh_blocks(txt: str):
    """Return (header_before_first_mesh, list of (mesh_name, full_block_text))."""
    matches = list(re.finditer(r"(?im)^\[mesh\]\r?\n([^\r\n]+)", txt))
    if not matches:
        return txt, []
    header = txt[: matches[0].start()]
    blocks = []
    for i, m in enumerate(matches):
        start = m.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(txt)
        blocks.append((m.group(1).strip(), txt[start:end]))
    return header, blocks


def parse_texttextures(txt: str) -> List[str]:
    return [m.group(1).strip() for m in re.finditer(r"(?im)^\[texttexture(?:_enh)?\]\r?\n([^\r\n]+)", txt)]


def detect_old_ddu_bcp_in_model(model_txt: str, tts: List[str]) -> Tuple[Optional[str], Optional[str], Set[str]]:
    """
    Detect:
      - old_ddu_mesh: mesh name holding the old DDU screen
      - old_bcp_mesh: mesh name holding the old BCP screen
      - old_button_meshes: set of mesh names for old DDU/BCP click buttons
    """
    _, blocks = split_model_mesh_blocks(model_txt)
    tt_name_by_idx = {i: n.lower() for i, n in enumerate(tts)}

    old_ddu = None
    old_bcp = None
    old_bcp_fallback = None
    old_buttons: Set[str] = set()

    for mname, blk in blocks:
        low = mname.lower()
        if low.startswith("newpaymentsystem\\") or low.startswith("newpaymentsystem/"):
            continue
        used_tts = {tt_name_by_idx.get(int(x), "") for x in re.findall(r"(?im)^\[useTextTexture\]\r?\n(\d+)", blk)}
        freetexs = {x.strip().lower() for x in re.findall(r"(?im)^\[matl_freetex\]\r?\n[^\r\n]+\r?\n([^\r\n]+)", blk)}
        mevents = {x.strip().lower() for x in re.findall(r"(?im)^\[mouseevent\]\r?\n([^\r\n]+)", blk)}

        is_epay = (
            "epay" in low
            or "alipay" in low
            or any("epay" in f or "alipay" in f for f in freetexs)
        )
        if not is_epay:
            if "ddu_txt" in used_tts or "ddu_monbg" in freetexs or ("ddu" in low and "ddu_mon.tga" in blk.lower()):
                if old_ddu is None:
                    old_ddu = mname
            if "bcp_monbg" in freetexs or ("bcp" in low and "ddu_mon.tga" in blk.lower()):
                if old_bcp is None:
                    old_bcp = mname
            elif "bcp_bigprice" in used_tts:
                if old_bcp_fallback is None:
                    old_bcp_fallback = mname
        if any(me.startswith("ddu_but_") or me == "ddu_login" for me in mevents):
            old_buttons.add(mname)

    if old_bcp is None:
        old_bcp = old_bcp_fallback

    return old_ddu, old_bcp, old_buttons


def analyze_texture_collisions(
    mod_tex_dir: Path,
    bus_tex_dir: Path,
    model_cfgs: List[Path],
    replaced_meshes_lower: Set[str],
) -> Tuple[List[str], List[str], Dict[str, str]]:
    """
    Returns:
      - safe_copy: mod filenames safe to copy directly into bus/Texture/
      - skip_identical: filenames already identical or intentionally kept (invisible.tga)
      - auto_rename: {orig_lower: new_name} for colliding textures used by unrelated meshes
    """
    # Map texture_lower -> set of mesh names (lower) using it across all active model cfgs
    tex_users: Dict[str, Set[str]] = {}
    for cfg in model_cfgs:
        txt = read_text_cp1252(cfg)
        _, blocks = split_model_mesh_blocks(txt)
        for mname, blk in blocks:
            for t in re.findall(r"(?im)^\[(?:matl|matl_change|matl_lightmap|matl_nightmap)\]\r?\n([^\r\n]+)", blk):
                tex_users.setdefault(t.strip().lower(), set()).add(mname.lower())

    safe_copy = []
    skip_list = []
    auto_rename: Dict[str, str] = {}

    for sp in package_files(mod_tex_dir, TEXTURE_SUFFIXES):
        fn = sp.name
        low = fn.lower()
        existing = resolve_ci(bus_tex_dir, fn)
        if existing is None:
            safe_copy.append(fn)
            continue
        if existing.read_bytes() == sp.read_bytes():
            skip_list.append(fn)
            continue
        if low == "invisible.tga":
            # Shared transparent placeholder; never overwrite a bus's invisible.tga
            skip_list.append(fn)
            continue
        users = tex_users.get(low, set())
        unrelated = users - replaced_meshes_lower
        if not unrelated:
            safe_copy.append(fn)
        else:
            auto_rename[low] = f"newddu_{fn}"
    return safe_copy, skip_list, auto_rename


def patch_model_cfg(
    cfg_path: Path,
    bcpddu_raw: str,
    old_ddu: Optional[str],
    old_bcp: Optional[str],
    old_buttons: Set[str],
    ddu_mount_rel: Optional[str],
    bcp_mount_rel: Optional[str],
    elec_var: str,
    tex_renames: Dict[str, str],
    backup: BackupManager,
) -> Tuple[int, int]:
    txt, enc = read_omsi_text(cfg_path)
    nl = "\r\n" if "\r\n" in txt else "\n"

    # Remove any prior NEWpaymentsystem install if re-running
    if "NEWpaymentsystem\\" in txt:
        txt = re.sub(
            r"(?is)\*{10,}\r?\nBCP\r?\n\*{10,}.*?(?=(?:\[mesh\]\r?\n(?!NEWpaymentsystem\\)|={5,}|\Z))",
            "",
            txt,
        )

    existing_tts = parse_texttextures(txt)
    existing_tt_map = {n.lower(): idx for idx, n in enumerate(existing_tts)}

    # Split bcpddu.txt into individual [texttexture*] blocks and mesh section
    m_mesh_start = re.search(r"(?m)^\*{10,}\r?\nBCP\r?\n\*{10,}", bcpddu_raw)
    assert m_mesh_start, "Could not locate BCP section header in bcpddu.txt"
    tt_section = bcpddu_raw[: m_mesh_start.start()]
    meshes_section = bcpddu_raw[m_mesh_start.start() :]

    # Parse all 21 texttexture blocks from bcpddu.txt
    tt_blocks = list(re.finditer(r"(?m)^(\d+)\r?\n(\[texttexture(?:_enh)?\]\r?\n([^\r\n]+).*?)(?=^\d+\r?\n\[texttexture|\Z)", tt_section, re.S))
    idx_map: Dict[int, int] = {}
    to_append: List[str] = []
    next_idx = len(existing_tts)

    for m in tt_blocks:
        pack_idx = int(m.group(1))
        block_body = m.group(2).strip()
        var_name = m.group(3).strip()
        if var_name.lower() in existing_tt_map:
            idx_map[pack_idx] = existing_tt_map[var_name.lower()]
        else:
            idx_map[pack_idx] = next_idx
            to_append.append(f"{next_idx}{nl}{block_body}")
            next_idx += 1

    # Adapt meshes_section: renumber [useTextTexture], adapt elec_real_main, rename colliding textures
    def renum_use_tt(m):
        old_n = int(m.group(2))
        return f"{m.group(1)}{idx_map[old_n]}"

    meshes_adapted = re.sub(r"(?im)^(\[useTextTexture\]\r?\n)(\d+)", renum_use_tt, meshes_section)
    if elec_var != "elec_real_main":
        meshes_adapted = re.sub(r"(?im)^elec_real_main(?=\r?$)", elec_var, meshes_adapted)
    for orig_low, new_name in tex_renames.items():
        meshes_adapted = re.sub(rf"(?im)^{re.escape(orig_low)}(?=\r?$)", new_name, meshes_adapted)
    meshes_adapted = meshes_adapted.replace("\r\n", "\n").replace("\n", nl).strip()

    # 1. Append new [texttexture*] entries right before the first [mesh]
    if to_append:
        m_first_mesh = re.search(r"(?im)^\[mesh\]", txt)
        assert m_first_mesh, f"No [mesh] found in {cfg_path.name}"
        insert_block = nl + (nl + nl).join(to_append) + nl + nl
        txt = txt[: m_first_mesh.start()] + insert_block + txt[m_first_mesh.start() :]

    # 2. Rebuild mesh list cleanly, preserving all non-DDU/BCP meshes (e.g. POS)
    header, blocks = split_model_mesh_blocks(txt)
    old_ddu_l = old_ddu.lower() if old_ddu else None
    old_bcp_l = old_bcp.lower() if old_bcp else None
    old_btn_l = {b.lower() for b in old_buttons}

    new_blocks = []
    inserted_new = False
    for mname, blk in blocks:
        low = mname.lower()
        if old_ddu_l and low == old_ddu_l:
            if ddu_mount_rel:
                new_blocks.append(f"[mesh]{nl}{ddu_mount_rel}{nl}{nl}")
            continue
        if old_bcp_l and low == old_bcp_l:
            if bcp_mount_rel:
                new_blocks.append(f"[mesh]{nl}{bcp_mount_rel}{nl}{nl}")
            new_blocks.append(meshes_adapted + nl + nl)
            inserted_new = True
            continue
        if low in old_btn_l:
            continue
        new_blocks.append(blk)

    if not inserted_new:
        new_blocks.append(nl + meshes_adapted + nl + nl)

    final_txt = header + "".join(new_blocks)
    backup.write_bytes(cfg_path, encode_omsi_text(final_txt, enc))
    return len(existing_tts), next_idx


# ---------------------------------------------------------------------------
# Sound CFG Patching
# ---------------------------------------------------------------------------

def patch_sound_cfg(
    snd_path: Path,
    part1_raw: str,
    part2_raw: str,
    ddu_3d: Tuple[float, float, float],
    bcp_3d: Tuple[float, float, float],
    is_b7rle: bool,
    backup: BackupManager,
) -> None:
    txt, enc = read_omsi_text(snd_path)
    nl = "\r\n" if "\r\n" in txt else "\n"

    # Strip old [sound] blocks that trigger ev_Stamper, ddu_doot1..4, bcp_tap_*, bcp_vol_test, or conditionSingle ddu_stby
    drop_triggers = {
        "ev_stamper",
        "ddu_doot1",
        "ddu_doot2",
        "ddu_doot3",
        "ddu_doot4",
        "bcp_tap_error",
        "bcp_vol_test",
        "bcp_tap_login",
    }
    parts = re.split(r"(?im)^(?=\[sound\])", txt)
    kept = [parts[0]]
    for blk in parts[1:]:
        trigs = {t.strip().lower() for t in re.findall(r"(?im)^\[trigger\]\r?\n([^\r\n]+)", blk)}
        conds = {c.strip().lower() for c in re.findall(r"(?im)^\[conditionSingle\]\r?\n([^\r\n]+)", blk)}
        if (trigs & drop_triggers) or ("ddu_stby" in conds):
            continue
        kept.append(blk)
    cleaned = "".join(kept).rstrip()

    # Format part1 (BCP) and part2 (DDU) with exact [3d] coordinates
    p1 = re.sub(
        r"(?m)^(\[3d\]\r?\n)-0\.1\r?\n5\.33\r?\n1\.6\r?\n",
        rf"\g<1>{bcp_3d[0]:.3f}{nl}{bcp_3d[1]:.3f}{nl}{bcp_3d[2]:.3f}{nl}",
        part1_raw,
    ).replace("\r\n", "\n").replace("\n", nl).strip()

    p2_lines = part2_raw.splitlines()
    # Skip leading Cantonese note line if present
    if p2_lines and not p2_lines[0].startswith("#") and not p2_lines[0].startswith("["):
        p2_lines = p2_lines[1:]
    p2 = nl.join(p2_lines)
    p2 = re.sub(
        r"(?m)^(\[3d\]\r?\n)0\.2\r?\n5\r?\n1\r?\n",
        rf"\g<1>{ddu_3d[0]:.3f}{nl}{ddu_3d[1]:.3f}{nl}{ddu_3d[2]:.3f}{nl}",
        p2,
    ).strip()

    addition = f"{nl}{nl}{p1}{nl}"
    if not is_b7rle:
        addition += f"{nl}{p2}{nl}"

    backup.write_bytes(snd_path, encode_omsi_text(cleaned + addition, enc))


# ---------------------------------------------------------------------------
# Post-Install Static Validation
# ---------------------------------------------------------------------------

def validate_installation(bus_dir: Path, active_buses: List[dict], is_b7rle: bool) -> List[str]:
    errors = []
    ddu_svar_path = resolve_ci(bus_dir, "Script/ddu_pos_stringvarlist.txt")
    ddu_svars = set(read_text_cp1252(ddu_svar_path).splitlines()) if ddu_svar_path else set()
    ddu_svars = {s.strip() for s in ddu_svars if s.strip()}

    checked_models = set()
    checked_sounds = set()

    for info in active_buses:
        bp = info["path"]
        parsed = parse_bus_file(bp)
        for sec in ("[varnamelist]", "[stringvarnamelist]", "[script]", "[constfile]"):
            for item in parsed["sections"].get(sec, []):
                if resolve_ci(bus_dir, item) is None:
                    errors.append(f"{bp.name} {sec}: missing {item}")

        mpath = resolve_ci(bus_dir, parsed["model"]) if parsed["model"] else None
        if mpath and str(mpath) not in checked_models:
            checked_models.add(str(mpath))
            mtxt = read_text_cp1252(mpath)
            tts = parse_texttextures(mtxt)
            new_meshes = re.findall(r"(?im)^\[mesh\]\r?\n(NEWpaymentsystem\\[^\r\n]+)", mtxt)
            for nm in new_meshes:
                if resolve_ci(bus_dir / "Model", nm.strip()) is None:
                    errors.append(f"{mpath.name}: missing mesh {nm.strip()}")
            m_sec = re.search(r"(?im)^\[mesh\]\r?\nNEWpaymentsystem\\BCP_n\.o3d.*?(?=^(?:\[mesh\]\r?\n(?!NEWpaymentsystem\\)|={5,}|\Z))", mtxt, re.S)
            if not m_sec:
                errors.append(f"{mpath.name}: NEWpaymentsystem\\BCP_n.o3d section not found")
            else:
                sec_txt = m_sec.group(0)
                used_idxs = [int(x) for x in re.findall(r"(?im)^\[useTextTexture\]\r?\n(\d+)", sec_txt)]
                for ui in used_idxs:
                    if ui >= len(tts):
                        errors.append(f"{mpath.name}: [useTextTexture] {ui} out of range (total {len(tts)})")
                used_names = {tts[ui] for ui in used_idxs if ui < len(tts)}
                missing_tt = set(PACK_TT_NAMES.values()) - used_names
                if missing_tt:
                    errors.append(f"{mpath.name}: missing texttexture bindings {sorted(missing_tt)}")
                for fv in re.findall(r"(?im)^\[matl_freetex\]\r?\n[^\r\n]+\r?\n([^\r\n]+)", sec_txt):
                    if fv.strip() not in ddu_svars:
                        errors.append(f"{mpath.name}: freetex var '{fv.strip()}' not in ddu_pos_stringvarlist.txt")
                for mt in set(re.findall(r"(?im)^\[(?:matl|matl_change|matl_lightmap|matl_nightmap)\]\r?\n([^\r\n]+)", sec_txt)):
                    if resolve_ci(bus_dir / "Texture", mt.strip()) is None:
                        errors.append(f"{mpath.name}: missing texture {mt.strip()}")

        spath = resolve_ci(bus_dir, parsed["sound"]) if parsed["sound"] else None
        if spath and str(spath) not in checked_sounds:
            checked_sounds.add(str(spath))
            stxt = read_text_cp1252(spath)
            expected_trigs = {"ev_Stamper": 5, "bcp_tap_error": 1, "bcp_vol_test": 1, "bcp_tap_login": 1}
            if not is_b7rle:
                expected_trigs.update({"ddu_doot1": 1, "ddu_doot2": 1, "ddu_doot3": 1, "ddu_doot4": 1})
            for trig, exp in expected_trigs.items():
                cnt = len(re.findall(rf"(?m)^{re.escape(trig)}\r?$", stxt))
                if cnt != exp:
                    errors.append(f"{spath.name}: trigger {trig} count={cnt} (expected {exp})")

    return errors


# ---------------------------------------------------------------------------
# Main Installer Orchestration
# ---------------------------------------------------------------------------

def main(argv=None, *, log=print, on_backup=None) -> int:
    parser = argparse.ArgumentParser(
        description="Automated installer for DDU_BCP_Remake_V.1 into OMSI 2 / openOMSI vehicles."
    )
    parser.add_argument("--mod", type=Path, help="Path to the DDU_BCP_Remake_V.1 ZIP or extracted folder")
    parser.add_argument("--bus", type=Path, help="Path to target vehicle folder (e.g. .../Vehicles/Volvo_B9TL_Volgren_KMB)")
    parser.add_argument("--omsi", type=Path, default=None, help="Path to OMSI 2 / openOMSI root (auto-detected if omitted)")
    parser.add_argument("--bus-files", nargs="+", default=None, help="Specific .bus filenames to patch (default: auto-detect active)")
    parser.add_argument("--dry-run", action="store_true", help="Analyze and preview all actions without modifying any files")
    parser.add_argument("--rollback", type=Path, default=None, help="Restore a previous _ddu_bcp_backup_* folder and exit")
    parser.add_argument("--b7rle", action="store_true", help="Target is Volvo B7RLE (skip sound part2)")
    parser.add_argument("--allow-scale", action="store_true", help="Allow uniform scaling if old DDU/BCP screen size differs from B7RLE")
    parser.add_argument("--no-keep-mounts", action="store_true", help="Do not extract non-DDU/BCP mount materials from compound old O3Ds")
    parser.add_argument("--engine-interlock", action="store_true", help="Patch engine_B9TL.osc with DDU login ignition interlock if matched")
    parser.add_argument("--emissive", type=float, default=None, help="Optional emissive RGB value for DDU screen/dest O3Ds (e.g. 1.1)")
    parser.add_argument("--arrow-emissive", type=float, default=None, help="Optional emissive RGB value for DDUn_ann_icon.o3d (e.g. 0.75)")
    args = parser.parse_args(argv)

    if args.rollback:
        return run_rollback(args.rollback, log)

    if not args.mod or not args.bus:
        parser.error("--mod and --bus are required (unless using --rollback)")

    backup = BackupManager(args.bus.resolve(), dry_run=args.dry_run)
    try:
        with open_package(args.mod.resolve()) as mod_dir:
            return install(args, mod_dir, log, backup)
    except (OSError, ValueError, zipfile.BadZipFile, zlib.error, KeyError, RuntimeError, AssertionError) as exc:
        log(f"[ERROR] {exc}")
        return 1
    finally:
        # Keep rollback available after a partial installation as well.
        bk_path = backup.save_manifest()
        if bk_path:
            log(f"\nBackup saved to: {bk_path}")
            if on_backup is not None:
                on_backup(bk_path)
            else:
                log(f'To undo: python3 {Path(__file__).name} --rollback "{bk_path}"')


def install(args, mod_dir, log, backup):
    bus_dir = args.bus.resolve()
    omsi_dir = args.omsi.resolve() if args.omsi else bus_dir.parent.parent

    if not bus_dir.is_dir():
        log(f"[ERROR] Target vehicle folder not found: {bus_dir}")
        return 1

    mode_tag = "[DRY-RUN] " if args.dry_run else ""
    log(f"{mode_tag}DDU/BCP Automated Installer")
    log(f"  Mod : {args.mod.resolve()}")
    log(f"  Bus : {bus_dir}")
    log(f"  OMSI: {omsi_dir}")

    # 1. Discover active .bus files
    active_buses, skipped_buses = discover_active_bus_files(bus_dir, args.bus_files)
    if skipped_buses:
        log("\nSkipped .bus files:")
        for name, reason in skipped_buses:
            log(f"  - {name}: {reason}")
    if not active_buses:
        log("[ERROR] No active .bus files found. Use --bus-files to specify explicitly.")
        return 1
    log("\nActive .bus files:")
    for b in active_buses:
        log(f"  + {b['name']} (model={b['model']}, sound={b['sound']})")

    # Gather unique model cfgs, sound cfgs, main scripts, and declared vars
    model_cfgs: Dict[str, Path] = {}
    sound_cfgs: Dict[str, Path] = {}
    main_scripts: Dict[str, Path] = {}
    all_declared_vars: Set[str] = set()

    for b in active_buses:
        mp = resolve_ci(bus_dir, b["model"])
        sp = resolve_ci(bus_dir, b["sound"])
        ms = resolve_ci(bus_dir, b["sections"]["[script]"][0])
        if mp:
            model_cfgs[str(mp)] = mp
        if sp:
            sound_cfgs[str(sp)] = sp
        if ms:
            main_scripts[str(ms)] = ms
        for vl in b["sections"].get("[varnamelist]", []):
            vp = resolve_ci(bus_dir, vl)
            if vp:
                all_declared_vars.update(x.strip().lower() for x in read_text_cp1252(vp).splitlines() if x.strip())

    # 2. Detect old DDU/BCP meshes across active model cfgs
    model_detections = {}
    all_replaced_lower: Set[str] = set()
    ref_old_ddu_o3d: Optional[Path] = None
    ref_old_bcp_o3d: Optional[Path] = None

    log("\nModel CFG analysis:")
    for mp in model_cfgs.values():
        mtxt = read_text_cp1252(mp)
        tts = parse_texttextures(mtxt)
        old_ddu, old_bcp, old_btns = detect_old_ddu_bcp_in_model(mtxt, tts)
        model_detections[str(mp)] = (old_ddu, old_bcp, old_btns)
        log(f"  {mp.name}: TTs={len(tts)}, old_ddu={old_ddu}, old_bcp={old_bcp}, old_buttons={len(old_btns)}")
        if old_ddu:
            all_replaced_lower.add(old_ddu.lower())
            if ref_old_ddu_o3d is None:
                ref_old_ddu_o3d = resolve_ci(bus_dir / "Model", old_ddu)
        if old_bcp:
            all_replaced_lower.add(old_bcp.lower())
            if ref_old_bcp_o3d is None:
                ref_old_bcp_o3d = resolve_ci(bus_dir / "Model", old_bcp)
        all_replaced_lower.update(x.lower() for x in old_btns)

    if ref_old_ddu_o3d is None or ref_old_bcp_o3d is None:
        log("[ERROR] Could not automatically locate both old DDU and old BCP .o3d meshes in active model cfgs.")
        log("        If upgrading an earlier installation, restore its backup first.")
        log("        Buses without existing DDU/BCP screens need manual placement.")
        return 1

    # 3. Compute O3D rigid transforms
    mod_o3d_dir = mod_dir / "Vehicle/Model/NEWpaymentsystem"
    src_ddu_c = extract_screen_corners(mod_o3d_dir / "DDUn.o3d", ["dduk_mon.tga"])
    dst_ddu_c = extract_screen_corners(ref_old_ddu_o3d, ["ddu_mon.tga", "dduk_mon.tga"])
    src_bcp_c = extract_screen_corners(mod_o3d_dir / "BCP_n.o3d", ["ddu_mon.tga"])
    dst_bcp_c = extract_screen_corners(ref_old_bcp_o3d, ["ddu_mon.tga"])

    if not src_ddu_c or not dst_ddu_c or not src_bcp_c or not dst_bcp_c:
        log("[ERROR] Could not extract 4 UV screen corners from old/new DDU or BCP meshes.")
        return 1

    R_ddu, sc_ddu, t_ddu, c_ddu, ratio_ddu, err_ddu = compute_rigid_transform(src_ddu_c, dst_ddu_c, args.allow_scale)
    R_bcp, sc_bcp, t_bcp, c_bcp, ratio_bcp, err_bcp = compute_rigid_transform(src_bcp_c, dst_bcp_c, args.allow_scale)
    ddu_3d = (c_ddu[0], c_ddu[2], c_ddu[1])
    bcp_3d = (c_bcp[0], c_bcp[2], c_bcp[1])

    log("\nO3D Rigid Transform Alignment:")
    log(f"  DDU ({ref_old_ddu_o3d.name}): scale=({ratio_ddu[0]:.4f}, {ratio_ddu[1]:.4f}), max_err={err_ddu:.3f} mm, [3d]={tuple(round(x,3) for x in ddu_3d)}")
    log(f"  BCP ({ref_old_bcp_o3d.name}): scale=({ratio_bcp[0]:.4f}, {ratio_bcp[1]:.4f}), max_err={err_bcp:.3f} mm, [3d]={tuple(round(x,3) for x in bcp_3d)}")
    if (err_ddu > 2.0 or err_bcp > 2.0) and not args.allow_scale:
        log("  [WARN] Alignment residual > 2 mm (old screen size differs). Re-run with --allow-scale if desired.")

    # 4. Texture collision analysis
    safe_tex, skip_tex, tex_renames = analyze_texture_collisions(
        mod_dir / "Vehicle/Texture",
        bus_dir / "Texture",
        list(model_cfgs.values()),
        all_replaced_lower,
    )
    log("\nTexture Collision Audit:")
    log(f"  Safe copy   : {safe_tex}")
    log(f"  Skipped     : {skip_tex}")
    log(f"  Auto-renamed: {tex_renames if tex_renames else 'none'}")

    # 5. Electrical & GPShoilun variable adaptation
    elec_var = "elec_real_main" if "elec_real_main" in all_declared_vars else "elec_busbar_main"
    missing_hoilun = [v for v in REQUIRED_HOILUN_VARS if v.lower() not in all_declared_vars]
    log("\nScript/Variable Adaptation:")
    log(f"  Electrical var : {elec_var}")
    log(f"  Missing hoilun : {missing_hoilun if missing_hoilun else 'none (GPShoilun present)'}")

    bcpddu_raw = read_text_cp1252(mod_dir / "Vehicle/Model/bcpddu.txt")
    scripts = {fn: (mod_dir / "Vehicle/Script" / fn).read_bytes() for fn in
               ("ddu_pos.osc", "ddu_pos_varlist.txt", "ddu_pos_stringvarlist.txt", "ddu_pos_constfile.txt")}
    shared = shared_textures(mod_dir, bus_dir, bcpddu_raw,
                             decode_omsi_bytes(scripts["ddu_pos.osc"], default_encoding="latin1")[0], log)
    sounds = mod_dir / "Vehicle/sound_MB"
    part1_raw = read_text_cp1252(sounds / "ddu for all bus part1.txt")
    part2_raw = read_omsi_text(sounds / "ddu for add bus part2 except b7rle.txt", default_encoding="utf-8")[0]
    meshes = {p.name.lower(): p for p in package_files(mod_o3d_dir, (".o3d",))}
    used = {name.lower() for name in re.findall(
        r"(?im)^\[mesh\]\r?\nNEWpaymentsystem[\\/]([^\\/\r\n]+\.o3d)", bcpddu_raw)}
    if not used or not used.issubset(meshes):
        raise ValueError(f"Check NEWpaymentsystem mesh references in bcpddu.txt. Missing: {sorted(used - meshes.keys())}")
    log(f"  Payment meshes: {len(used)} referenced, {len(meshes) - len(used)} unused")

    # 6. Copy local files, then shared display assets.
    for fn in safe_tex:
        backup.copy_file(mod_dir / "Vehicle/Texture" / fn, bus_dir / "Texture" / fn)
    if tex_renames:
        for sp in package_files(mod_dir / "Vehicle/Texture", TEXTURE_SUFFIXES):
            if sp.name.lower() in tex_renames:
                backup.copy_file(sp, bus_dir / "Texture" / tex_renames[sp.name.lower()])

    for sp in package_files(mod_dir / "Vehicle/Texture/newddu", TEXTURE_SUFFIXES):
        backup.copy_file(sp, bus_dir / "Texture/newddu" / sp.name)

    # Scripts (patch ddu_pos.osc if any top-level texture was auto-renamed; patch varlist if hoilun missing)
    for fn, data in scripts.items():
        if fn == "ddu_pos.osc" and tex_renames:
            txt_osc, enc = decode_omsi_bytes(data)
            for orig_low, new_name in tex_renames.items():
                txt_osc = re.sub(rf"(?i)(?<=\\){re.escape(orig_low)}", new_name, txt_osc)
            data = encode_omsi_text(txt_osc, enc)
        if fn == "ddu_pos_varlist.txt" and missing_hoilun:
            txt_vl, enc = decode_omsi_bytes(data)
            txt_vl = txt_vl.rstrip() + "\r\n" + "\r\n".join(missing_hoilun) + "\r\n"
            data = encode_omsi_text(txt_vl, enc)
        backup.write_bytes(bus_dir / "Script" / fn, data)

    # Sound WAVs -> into every unique sound folder used by active buses
    sound_dirs = {sp.parent for sp in sound_cfgs.values()}
    for sdir in sound_dirs:
        for wp in package_files(sounds, (".wav",)):
            backup.copy_file(wp, sdir / wp.name)

    # Fonts -> OMSI/Fonts
    omsi_fonts = omsi_dir / "Fonts"
    for fp in package_files(mod_dir / "Fonts", (".oft", ".bmp")):
        tp = resolve_ci(omsi_fonts, fp.name) or omsi_fonts / fp.name
        if not tp.exists() or tp.read_bytes() != fp.read_bytes():
            backup.copy_file(fp, tp)
    for source, target in shared:
        if not target.exists() or target.read_bytes() != source.read_bytes():
            backup.copy_file(source, target)

    # 7. Transform the meshes referenced by bcpddu.txt and extract compound mounts.
    dst_o3d_dir = bus_dir / "Model/NEWpaymentsystem"
    screen_emissive_targets = {
        "ddun.o3d": "dduk_mon.tga",
        "ddun_dest_zh.o3d": None,
        "ddun_dir_zh0.o3d": None,
        "ddun_dir_zh1.o3d": None,
    }
    for low in sorted(used):
        sp = meshes[low]
        is_bcp = low.startswith("bcp") or low == "ddun_login.o3d"
        R, sc, t = (R_bcp, sc_bcp, t_bcp) if is_bcp else (R_ddu, sc_ddu, t_ddu)
        em_rgb = None
        em_matl = None
        if args.emissive is not None and low in screen_emissive_targets:
            em_rgb = (args.emissive, args.emissive, args.emissive)
            em_matl = screen_emissive_targets[low]
        elif args.arrow_emissive is not None and low == "ddun_ann_icon.o3d":
            em_rgb = (args.arrow_emissive, args.arrow_emissive, args.arrow_emissive)
            em_matl = None
        out_bytes = transform_o3d_bytes(sp.read_bytes(), R, sc, t, tex_renames, em_rgb, em_matl)
        backup.write_bytes(dst_o3d_dir / sp.name, out_bytes)

    ddu_mount_rel = None
    bcp_mount_rel = None
    if not args.no_keep_mounts:
        ddu_mount = extract_mount_o3d_bytes(ref_old_ddu_o3d, DDU_BCP_UNIT_MATLS)
        if ddu_mount:
            mbytes, mmatls = ddu_mount
            ddu_mount_rel = f"NEWpaymentsystem\\{ref_old_ddu_o3d.stem}_mount.o3d"
            backup.write_bytes(bus_dir / "Model" / ddu_mount_rel.replace("\\", "/"), mbytes)
            log(f"  Extracted DDU mount -> {ddu_mount_rel} (matls={mmatls})")
        bcp_mount = extract_mount_o3d_bytes(ref_old_bcp_o3d, DDU_BCP_UNIT_MATLS)
        if bcp_mount:
            mbytes, mmatls = bcp_mount
            bcp_mount_rel = f"NEWpaymentsystem\\{ref_old_bcp_o3d.stem}_mount.o3d"
            backup.write_bytes(bus_dir / "Model" / bcp_mount_rel.replace("\\", "/"), mbytes)
            log(f"  Extracted BCP mount -> {bcp_mount_rel} (matls={mmatls})")

    # 8. Patch .bus, main scripts, optional engine interlock
    for b in active_buses:
        ch = patch_bus_registration(b["path"], backup)
        if ch:
            log(f"  {mode_tag}Patched {b['name']}: {ch}")
    for ms in main_scripts.values():
        ch = patch_main_script(ms, backup)
        if ch:
            log(f"  {mode_tag}Patched {ms.name}: {ch}")
    if args.engine_interlock:
        ep = patch_engine_interlock(bus_dir, active_buses, backup)
        if ep:
            log(f"  {mode_tag}Patched engine interlock: {ep}")

    # 9. Patch model_*.cfg
    for mp in model_cfgs.values():
        old_ddu, old_bcp, old_btns = model_detections[str(mp)]
        before_tt, after_tt = patch_model_cfg(
            mp, bcpddu_raw, old_ddu, old_bcp, old_btns, ddu_mount_rel, bcp_mount_rel, elec_var, tex_renames, backup
        )
        log(f"  {mode_tag}Patched {mp.name}: TTs {before_tt} -> {after_tt}")

    # 10. Patch Sound_*.cfg
    for sp in sound_cfgs.values():
        patch_sound_cfg(sp, part1_raw, part2_raw, ddu_3d, bcp_3d, args.b7rle, backup)
        log(f"  {mode_tag}Patched {sp.name}")

    # 11. Run static validation (on real runs)
    if not args.dry_run:
        errs = validate_installation(bus_dir, active_buses, args.b7rle)
        if errs:
            log("\n[VALIDATION FAILED]")
            for e in errs:
                log(f"  - {e}")
            return 2
        log("\n[VALIDATION PASSED] All static checks passed with 0 errors!")
    else:
        log("\n[DRY-RUN COMPLETE] No files were modified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
