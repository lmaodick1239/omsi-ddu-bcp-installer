# Technical Documentation — `install_ddu_bcp.py`

🌐 **Language / 語言:** **English (Technical)** | [繁體中文（技術說明書）](README2_zh.md)  
👋 **Looking for the simple step-by-step guide?** [Easy Guide (English)](README.md) | [超簡單教學（繁體中文）](README_zh.md)

---

## 1. Architecture Overview

`install_ddu_bcp.py` is a single-file, zero-dependency Python 3 installer (standard library only) designed to automate installing the `DDU_BCP_Remake_V.1` KMB Octopus DDU/BCP package into arbitrary OMSI 2 / openOMSI vehicles.

### Execution Pipeline

1. **Active `.bus` Discovery**: Scans `<bus>/*.bus`, ignores backup/copy filenames (`bak`, `copy`, `kopie`), and filters out broken legacy variants whose `[model]`, `[sound]`, or primary `[script]` paths do not resolve on disk (case-insensitively for Linux/openOMSI compatibility).
2. **Model CFG Analysis**: Parses every active `model_*.cfg` to locate:
   - Existing `[texttexture]` / `[texttexture_enh]` indices.
   - The old DDU mesh (via `[useTextTexture]` -> `ddu_txt`, `[matl_freetex]` -> `ddu_monbg`, or `ddu_mon.tga` fallback).
   - The old BCP mesh (via `[useTextTexture]` -> `bcp_bigprice`, `[matl_freetex]` -> `bcp_monbg`, or `ddu_mon.tga` fallback).
   - Old DDU/BCP click-target meshes (`[mouseevent]` matching `ddu_but_*` or `ddu_login`).
3. **O3D Rigid Transform Fitting**: Computes exact 3D rigid transforms $(R, t)$ for the DDU group (43 meshes) and BCP group (8 meshes: `bcp_*` + `ddun_login.o3d`) directly from the 4 UV screen corners.
4. **Texture Collision Audit**: Classifies every top-level texture in `Vehicle/Texture/` as `safe_copy`, `skip`, or `auto_rename` based on byte equality and cross-mesh usage across all active `model_*.cfg` files.
5. **Script & Variable Auto-Adaptation**: Inspects all registered `[varnamelist]` files to detect `elec_real_main` vs `elec_busbar_main` and missing `hoilun_*` / `NewKailun_*` variables.
6. **Asset Deployment**: Copies textures, `Texture/newddu/*`, `Script/ddu_pos*`, `Sound*/` WAVs, `Fonts/*`, and shared `GX7767Electronics/{GX7767_bcpddu,GX7767_DDUDestination}` images next to the bus folder with automatic `chmod +w` handling for read-only NTFS-extracted assets.
7. **Binary O3D Transformation & Compound Mount Extraction**: Transforms all 51 `NEWpaymentsystem/*.o3d` meshes in binary form, rewrites renamed material strings, optionally updates emissive RGB floats, and extracts non-DDU/BCP mount geometry from compound old O3Ds into `*_mount.o3d`.
8. **Configuration Patching**: Updates `.bus`, main `.osc` (`{init}`/`{frame}`), optional `engine_B9TL.osc`, `model_*.cfg`, and `Sound_*.cfg` while preserving CP1252 encoding and CRLF/LF line endings.
9. **Backup Manifest & Rollback**: Records every overwritten file and newly created path in `_ddu_bcp_backup_<timestamp>/backup_manifest.json` for rollback. Same-named light and dark images have separate backups. If another vehicle under the same parent has `Script/ddu_pos.osc`, rollback preserves shared images and fonts.
10. **Post-Install Static Validation**: Verifies every registered `.bus` entry, `NEWpaymentsystem\*.o3d` path, all 21 `[useTextTexture]` bindings, all `[matl_freetex]` stringvar declarations, all referenced textures, and all required sound triggers.

---

## 2. Binary O3D Format & Rigid Transform Math

### O3D Binary Layout
The parser (`parse_o3d` / `serialize_o3d`) supports OMSI O3D versions 1–7 (both 16-bit and 32-bit vertex/triangle indices via `opts & 1`):
- Header: magic `0x84 0x19`, version byte, optional 5-byte extended header (`opts` + 4-byte encryption key when `ver > 3`).
- `0x17` Vertex chunk: `cnt` × 32-byte records `<8f>` `(x, y, z, nx, ny, nz, u, v)`.
- `0x49` Triangle chunk: `cnt` × `<3IH>` (long indices) or `<3HH>` (short indices) `(i0, i1, i2, matl_idx)`.
- `0x26` Material chunk: `cnt` × (44-byte float block `<11f>` + length-prefixed `latin1` texture name). Bytes `28..40` of the 44-byte block store the emissive RGB `<3f>`.
- Trailing chunks (`0x79` bones/transform matrix, etc.) are preserved verbatim.

### UV-Corner Rigid Transform
For both DDU (`DDUn.o3d` `dduk_mon.tga` -> old DDU `ddu_mon.tga`) and BCP (`BCP_n.o3d` `ddu_mon.tga` -> old BCP `ddu_mon.tga`):
1. Locate the 4 screen quad vertices closest to UV coordinates `(0,0)`, `(1,0)`, `(0,1)`, `(1,1)`.
2. Construct an orthonormal right-handed local frame $(e_x, e_y, e_z)$ and centroid $c$ for both source ($S$) and destination ($D$) quads:
   - $e_x = \text{unit}\big((p_{\text{TR}} - p_{\text{TL}}) + (p_{\text{BR}} - p_{\text{BL}})\big)$
   - $e_z = \text{unit}\big(e_x \times ((p_{\text{BL}} - p_{\text{TL}}) + (p_{\text{BR}} - p_{\text{TR}}))\big)$
   - $e_y = \text{unit}(e_z \times e_x)$
3. Compute the rotation matrix $R = D S^T$, optional uniform scale $s$ (`--allow-scale`, default `1.0`), and translation $t = c_{\text{dst}} - s R c_{\text{src}}$.
4. Transform every vertex position as $p' = s R p + t$ and every normal as $n' = \text{unit}(R n)$.
5. Derive OMSI `[3d]` sound coordinates from the destination screen center $c_{\text{dst}} = (x, y, z)$ as `(x, z, y)` (OMSI sound space swaps Y/Z relative to O3D mesh space).

---

## 3. Compound-Mesh Mount Extraction

Many HK OMSI buses merge the old DDU/BCP unit with its mounting bracket or handrail pole into a single `.o3d` (e.g., `dash_ddu.o3d` containing `grey2.tga` + `pc4053_tv2.tga` alongside `octopus_b.tga` + `ddu_mon.tga`).

When `--no-keep-mounts` is not set:
- `extract_mount_o3d_bytes()` filters out materials belonging to the old unit (`ddu_mon.tga`, `dduk_mon.tga`, `octopus.tga`, `octopus_b.tga`, `octopus_b_lm.tga`, `reg.bmp`).
- If any triangles remain, it compacts the surviving vertices, remaps triangle and material indices, writes `Model/NEWpaymentsystem/<stem>_mount.o3d`, and keeps a `[mesh]` entry for it in `model_*.cfg`.

---

## 4. Texture Collision Resolution

For each top-level file in `Vehicle/Texture/`:
1. **Not present in target** → `safe_copy`.
2. **Byte-identical to target** → `skip`.
3. **`invisible.tga`** → `skip` (shared transparent placeholder used by dozens of unrelated click meshes).
4. **Different bytes, used ONLY by replaced DDU/BCP meshes** → `safe_copy` (original backed up).
5. **Different bytes, also used by unrelated meshes** → `auto_rename` to `newddu_<filename>`, automatically rewriting:
   - Material strings inside all copied `NEWpaymentsystem/*.o3d` files.
   - Material lines inside the pasted `bcpddu.txt` mesh blocks.
   - Texture paths inside `Script/ddu_pos.osc`.

---

## 5. Config & Script Patching Rules

- **`.bus` files**: Matches `(?:^|\\)ddu(?:_pos)?_varlist\.txt$`, `_stringvarlist.txt`, `.osc`, and `_constfile.txt` (including subfolder paths like `script\2022\ddu.osc`) via `re.search()`, replacing in-place or appending and updating section counts.
- **Main `.osc` script**: Ensures `(M.L.ddu_init)` in `{init}` and `(M.L.ddu_frame)` in `{frame}`, automatically upgrading legacy `(M.L.DDU)` / `(M.L.ddu_Init)` calls.
- **Electrical & GPShoilun adaptation**:
  - If `elec_real_main` is absent from all registered varlists, rewrites `elec_real_main` → `elec_busbar_main` in the pasted `model_*.cfg` blocks.
  - Appends any missing `hoilun_*` / `NewKailun_*` variables to `Script/ddu_pos_varlist.txt`.
- **`model_*.cfg`**:
  - Reuses existing `[texttexture]` slots when variable names match (e.g., `ddu_txt`, `bcp_bigprice`) and appends only missing entries before the first `[mesh]`.
  - Renumbers every `[useTextTexture]` in `bcpddu.txt` to match the target file's actual 0-based order.
  - Replaces old DDU, old BCP, and old `ddu_but_*` / `ddu_login` click meshes while preserving interleaved meshes (such as `pos_*`).
- **`Sound_*.cfg`**:
  - Strips existing `[sound]` blocks whose `[trigger]` is `ev_Stamper`, `ddu_doot1..4`, `bcp_tap_error`, `bcp_vol_test`, `bcp_tap_login`, or `[conditionSingle]` `ddu_stby`.
  - Appends `part1` (BCP) and `part2` (DDU, unless `--b7rle`) with exact `[3d]` coordinates.

---

## Package layouts

Pass the ZIP directly or extract it first. The installer locates `Vehicle/Model/bcpddu.txt`, checks ZIP integrity for installation files and transforms only meshes listed in the snippet. Shared textures are installed beside the bus because the model and script use relative paths. The OMSI root selects the Fonts directory. Legacy `Vehicle/Texture/newddu` and top-level `GX7767_DDUDestination` remain supported. Authoring files and optional images in `resources/` are excluded.

## 6. CLI Reference

```text
python3 install_ddu_bcp.py [OPTIONS]
```

| Flag | Description |
|---|---|
| `--mod <PATH>` | Path to a `DDU_BCP_Remake_V.1` ZIP or extracted directory (required unless `--rollback`). |
| `--bus <PATH>` | Path to target vehicle folder inside `Vehicles/` (required unless `--rollback`). |
| `--omsi <PATH>` | Path to OMSI 2 / openOMSI root directory (default: `<bus>/../..`). |
| `--bus-files <FILE...>` | Explicit `.bus` filenames to patch (overrides auto-discovery). |
| `--dry-run` | Run full analysis and print planned changes without modifying any files. |
| `--rollback <BACKUP_DIR>` | Undo tracked changes, keeping shared assets when another DDU installation is detected. |
| `--b7rle` | Target is Volvo B7RLE (skips `part2` sound block). |
| `--allow-scale` | Apply uniform scale when old DDU/BCP screen dimensions differ from B7RLE. |
| `--no-keep-mounts` | Disable automatic compound-mesh mount extraction. |
| `--engine-interlock` | Patch `engine_B9TL.osc` with `(L.L.ddu_login) 1 = &&` if matched. |
| `--emissive <FLOAT>` | Set emissive RGB on DDU screen/destination O3Ds (`DDUn.o3d`, `DDUn_dest_zh.o3d`, `DDUn_dir_zh0.o3d`, `DDUn_dir_zh1.o3d`). |
| `--arrow-emissive <FLOAT>` | Set emissive RGB on `DDUn_ann_icon.o3d`. |

### Exit Codes
- `0`: Success (dry-run complete, install + validation passed, or rollback succeeded).
- `1`: Pre-flight error (invalid mod/bus path, no active `.bus`, or missing old DDU/BCP anchor meshes).
- `2`: Install completed, but post-install static validation reported errors.

---

## 7. Known Limitations

- **Buses without an existing DDU/BCP**: Requires at least one old DDU and one old BCP screen quad (`ddu_mon.tga`) to compute the 3D rigid transform; buses without them need manual 3D placement in Blender.
- **Multi-variant buses with differently positioned BCPs**: When a single vehicle folder has multiple `model_*.cfg` files whose old BCPs sit in different 3D positions (e.g., `dash_bcp.o3d` vs `2022\dash_bcp_Spai.o3d`), the installer aligns to the first detected reference mesh; use `--bus-files` if variants need separate handling.
- **Runtime visual verification**: Static checks cannot verify in-game lighting/emissive balance or shader appearance; inspect in OMSI 2 / openOMSI and tune `--emissive` if needed.
