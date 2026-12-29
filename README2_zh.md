# 技術說明書 — `install_ddu_bcp.py`

🌐 **Language / 語言:** [English (Technical)](README2.md) | **繁體中文（技術說明書）**  
👋 **想睇超簡單新手教學？** [Easy Guide (English)](README.md) | [超簡單教學（繁體中文）](README_zh.md)

---

## 1. 系統架構與執行流程

`install_ddu_bcp.py` 係一個單檔、零外部相依（只使用 Python 3 標準函式庫）嘅自動化安裝工具，專為將 `DDU_BCP_Remake_V.1`（新版九巴八達通 DDU／BCP 套件）移植至任意 OMSI 2／openOMSI 車輛而設計。

### 執行管線（Pipeline）

1. **活躍 `.bus` 檔自動偵測**：掃描 `<bus>/*.bus`，自動略過備份／複本檔名（`bak`、`copy`、`kopie`），並過濾掉 `[model]`、`[sound]` 或主 `[script]` 路徑不存在嘅舊版失效 `.bus` 檔（支援 Linux／openOMSI 大小寫無關路徑解析）。
2. **Model CFG 解析**：分析所有活躍嘅 `model_*.cfg`，自動找出：
   - 現有 `[texttexture]`／`[texttexture_enh]` 列表與索引編號。
   - 舊版 DDU 模型（透過 `[useTextTexture]` 指向 `ddu_txt`、`[matl_freetex]` 指向 `ddu_monbg` 或 `ddu_mon.tga` 偵測）。
   - 舊版 BCP 模型（透過 `[useTextTexture]` 指向 `bcp_bigprice`、`[matl_freetex]` 指向 `bcp_monbg` 或 `ddu_mon.tga` 偵測）。
   - 舊版按鍵點擊模型（`[mouseevent]` 為 `ddu_but_*` 或 `ddu_login`）。
3. **O3D 剛體變換擬合**：直接從螢幕四個 UV 頂點計算 DDU 群組（43 個模型）及 BCP 群組（8 個模型：`bcp_*` + `ddun_login.o3d`）嘅精確 3D 剛體變換 $(R, t)$。
4. **貼圖衝突分析**：逐一比對 `Vehicle/Texture/` 頂層貼圖，按位元組內容與所有活躍 `model_*.cfg` 嘅跨模型引用情況，自動分類為 `safe_copy`、`skip` 或 `auto_rename`。
5. **腳本與變數自動適配**：掃描所有已註冊嘅 `[varnamelist]`，自動偵測電力變數（`elec_real_main` vs `elec_busbar_main`）及缺失嘅 `hoilun_*`／`NewKailun_*` 變數。
6. **資源部署**：複製貼圖、`Texture/newddu/*`、`Script/ddu_pos*`、聲效 WAV、`Fonts/*` 及巴士資料夾旁邊嘅 `GX7767Electronics/{GX7767_bcpddu,GX7767_DDUDestination}` 共用貼圖，並自動修復由 NTFS／Windows 解壓造成嘅唯讀權限（`chmod +w`）。
7. **二進位 O3D 變換與複合支架抽取**：直接於二進位層級變換 51 個 `NEWpaymentsystem/*.o3d`、重寫已改名嘅材質名稱、按需寫入自發光（Emissive RGB），並從複合舊模型自動抽出非 DDU／BCP 嘅支架／扶手成為 `*_mount.o3d`。
8. **設定檔修補**：更新 `.bus`、主腳本 `.osc`（`{init}`／`{frame}`）、可選嘅 `engine_B9TL.osc`、`model_*.cfg` 及 `Sound_*.cfg`，全程保留 CP1252 編碼與原始換行格式（CRLF／LF）。
9. **備份清單與一鍵還原**：所有被覆寫及新建嘅檔案均記錄於 `_ddu_bcp_backup_<timestamp>/backup_manifest.json`，同名嘅淺色同深色貼圖會分開備份。如果同一層嘅其他巴士有 `Script/ddu_pos.osc`，還原時會保留共用貼圖同字型。
10. **安裝後靜態驗證**：自動驗證所有 `.bus` 註冊路徑、`NEWpaymentsystem\*.o3d`、21 個 `[useTextTexture]` 對應、所有 `[matl_freetex]` 字串變數宣告、貼圖存在性及聲效觸發器數量。

---

## 2. 二進位 O3D 格式與剛體變換數學

### O3D 二進位結構
解析器（`parse_o3d`／`serialize_o3d`）支援 OMSI O3D v1–v7（包括透過 `opts & 1` 判斷 16-bit 與 32-bit 索引）：
- 檔頭：Magic `0x84 0x19`、版本位元組；當 `ver > 3` 時包含 5 位元組延伸標頭（`opts` + 4 位元組加密金鑰）。
- `0x17` 頂點區塊：`cnt` × 32 位元組 `<8f>` `(x, y, z, nx, ny, nz, u, v)`。
- `0x49` 三角形區塊：`cnt` × `<3IH>`（長索引）或 `<3HH>`（短索引）`(i0, i1, i2, matl_idx)`。
- `0x26` 材質區塊：`cnt` ×（44 位元組浮點數區塊 `<11f>` + 長度前綴 `latin1` 貼圖名）。其中第 `28..40` 位元組為自發光 RGB `<3f>`。
- 尾部區塊（如 `0x79` 骨骼／變換矩陣）原封不動保留。

### UV 四角剛體變換演算法
分別對 DDU（`DDUn.o3d` `dduk_mon.tga` → 舊 DDU `ddu_mon.tga`）及 BCP（`BCP_n.o3d` `ddu_mon.tga` → 舊 BCP `ddu_mon.tga`）執行：
1. 找出最接近 UV 座標 `(0,0)`、`(1,0)`、`(0,1)`、`(1,1)` 嘅四個螢幕頂點。
2. 為來源（$S$）與目標（$D$）螢幕建立右手正交局部座標系 $(e_x, e_y, e_z)$ 與幾何中心 $c$：
   - $e_x = \text{unit}\big((p_{\text{TR}} - p_{\text{TL}}) + (p_{\text{BR}} - p_{\text{BL}})\big)$
   - $e_z = \text{unit}\big(e_x \times ((p_{\text{BL}} - p_{\text{TL}}) + (p_{\text{BR}} - p_{\text{TR}}))\big)$
   - $e_y = \text{unit}(e_z \times e_x)$
3. 計算旋轉矩陣 $R = D S^T$、可選等比縮放 $s$（`--allow-scale`，預設 `1.0`）及平移向量 $t = c_{\text{dst}} - s R c_{\text{src}}$。
4. 對每個頂點套用位置變換 $p' = s R p + t$ 及法線單位化旋轉 $n' = \text{unit}(R n)$。
5. 由目標螢幕中心 $c_{\text{dst}} = (x, y, z)$ 換算 OMSI 聲效 `[3d]` 座標 `(x, z, y)`（OMSI 聲效座標與 O3D 座標嘅 Y／Z 軸對調）。

---

## 3. 複合模型支架自動抽取

不少香港 OMSI 巴士會將舊版 DDU／BCP 與固定支架或扶手柱合併於同一個 `.o3d` 內（例如 `dash_ddu.o3d` 同時包含 `grey2.tga`、`pc4053_tv2.tga` 支架與 `octopus_b.tga`、`ddu_mon.tga` 機身）。

在未指定 `--no-keep-mounts` 時：
- `extract_mount_o3d_bytes()` 會濾除屬於舊機本身嘅材質（`ddu_mon.tga`、`dduk_mon.tga`、`octopus.tga`、`octopus_b.tga`、`octopus_b_lm.tga`、`reg.bmp`）。
- 若仍有剩餘三角形，則自動壓縮頂點表、重新映射三角形與材質索引，輸出至 `Model/NEWpaymentsystem/<stem>_mount.o3d`，並於 `model_*.cfg` 保留其 `[mesh]` 區塊，避免浮空或重疊閃爍（z-fighting）。

---

## 4. 貼圖衝突處理策略

對 `Vehicle/Texture/` 內每個頂層貼圖檔案：
1. **目標車輛不存在同名檔** → `safe_copy`。
2. **與目標檔案位元組完全一致** → `skip`。
3. **`invisible.tga`** → `skip`（多數車內透明點擊區共用此檔，絕不覆寫）。
4. **內容不同，但只被即將替換嘅舊 DDU／BCP 模型使用** → `safe_copy`（原檔自動備份）。
5. **內容不同，且被其他非 DDU／BCP 模型共用** → 自動更名（`auto_rename`）為 `newddu_<檔名>`，並同步重寫：
   - 所有已複製 `NEWpaymentsystem/*.o3d` 內部嘅材質名稱字串；
   - 貼入 `model_*.cfg` 嘅 `bcpddu.txt` 材質行；
   - `Script/ddu_pos.osc` 內嘅對應貼圖路徑。

---

## 5. 設定檔與腳本修補規則

- **`.bus` 檔案**：以 `re.search()` 匹配 `(?:^|\\)ddu(?:_pos)?_varlist\.txt$`、`_stringvarlist.txt`、`.osc` 及 `_constfile.txt`（支援子資料夾路徑如 `script\2022\ddu.osc`），原地替換並清除重複項，或自動追加並遞增區塊計數。
- **主腳本 `.osc`**：確保 `{init}` 內有 `(M.L.ddu_init)`、`{frame}` 內有 `(M.L.ddu_frame)`，自動升級舊式 `(M.L.DDU)` 或大小寫不一致嘅 `(M.L.ddu_Init)`。
- **電力與報站機適配**：
  - 若所有已註冊 varlist 均無 `elec_real_main`，自動將貼入 `model_*.cfg` 嘅 `elec_real_main` 替換為 `elec_busbar_main`。
  - 若目標車無 GPShoilun 報站機，自動將缺失嘅 `hoilun_*`／`NewKailun_*` 變數補入 `Script/ddu_pos_varlist.txt`。
- **`model_*.cfg`**：
  - 自動重用已存在嘅同名 `[texttexture]`（如 `ddu_txt`、`bcp_bigprice`），僅將缺少嘅項目插入第一個 `[mesh]` 之前。
  - 重新編排 `bcpddu.txt` 內全部 `[useTextTexture]` 編號以符合目標檔案嘅 0-based 順序。
  - 移除舊 DDU、舊 BCP 及 `ddu_but_*`／`ddu_login` 點擊模型，同時保留穿插其中嘅其他模型（如 `pos_*`）。
- **`Sound_*.cfg`**：
  - 自動移除舊有嘅 `ev_Stamper`、`ddu_doot1..4`、`bcp_tap_error`、`bcp_vol_test`、`bcp_tap_login` 及 `ddu_stby` 聲效區塊，防止拍卡雙重提示音。
  - 寫入套用精確 `[3d]` 座標嘅 `part1`（BCP）與 `part2`（DDU；`--b7rle` 時略過）。

---

## 6. 命令列參數一覽

```text
python3 install_ddu_bcp.py [選項]
```

| 參數 | 說明 |
|---|---|
| `--mod <路徑>` | `DDU_BCP_Remake_V.1` ZIP 或已解壓資料夾路徑（使用 `--rollback` 以外必填）。 |
| `--bus <路徑>` | 目標車輛資料夾路徑（位於 `Vehicles/` 下；`--rollback` 以外必填）。 |
| `--omsi <路徑>` | OMSI 2／openOMSI 根目錄（預設自動推算為 `<bus>/../..`）。 |
| `--bus-files <檔名...>` | 手動指定要修改嘅 `.bus` 檔案（覆蓋自動偵測）。 |
| `--dry-run` | 預覽模式：完整分析並輸出計畫變更，但不修改任何檔案。 |
| `--rollback <備份資料夾>` | 依 `backup_manifest.json` 還原有記錄嘅檔案，保留其他 DDU 安裝需要嘅共用檔案。 |
| `--b7rle` | 目標車輛為 Volvo B7RLE（略過聲效 `part2`）。 |
| `--allow-scale` | 當舊螢幕尺寸與 B7RLE 不同時，允許等比縮放對齊。 |
| `--no-keep-mounts` | 停用複合舊模型支架自動抽取。 |
| `--engine-interlock` | 若偵測到相符嘅 `engine_B9TL.osc`，自動加入 `(L.L.ddu_login) 1 = &&` 撻車鎖定檢查。 |
| `--emissive <數值>` | 設定 DDU 螢幕／目的地 O3D 自發光 RGB（如 `1.1`）。 |
| `--arrow-emissive <數值>` | 設定報站箭咀 `DDUn_ann_icon.o3d` 自發光 RGB（如 `0.75`）。 |

### 結束代碼（Exit Codes）
- `0`：成功（試跑完成、安裝並通過靜態驗證、或還原成功）。
- `1`：前置檢查失敗（路徑無效、找不到活躍 `.bus` 或找不到舊 DDU／BCP 對位模型）。
- `2`：安裝已完成，但靜態驗證發現異常。

---

## 7. 已知限制

- **原本無舊版 DDU／BCP 嘅車輛**：剛體對位需要目標車至少存在一組舊 DDU 與舊 BCP 螢幕四邊形（`ddu_mon.tga`）；完全無舊機嘅車輛仍需於 Blender 手動擺位。
- **同一資料夾內不同變體嘅 BCP 位置不一致**：若同一車輛資料夾包含多個 `model_*.cfg` 且各自嘅舊 BCP 座標不同（例如 `dash_bcp.o3d` 與 `2022\dash_bcp_Spai.o3d`），預設以第一個偵測到嘅參考模型為準；如有需要可配合 `--bus-files` 分開處理。
- **遊戲內視覺微調**：靜態驗證無法判斷實際車廂光影下嘅螢幕亮度，建議入遊戲檢查後再視需要以 `--emissive` 調整。
