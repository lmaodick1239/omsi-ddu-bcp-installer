# OMSI 2 新九巴八達通機一鍵安裝工具（`DDU_BCP_Remake_V.1`）

🌐 **Language / 語言:** [English (Easy Guide)](README.md) | **繁體中文（超簡單教學）**  
🔧 **想睇進階技術原理？** [Technical Docs (English)](README2.md) | [技術說明書（繁體中文）](README2_zh.md)

---

## 呢個係乜嘢嚟？

平時想將新版九巴八達通機（**DDU 車長顯示器 / BCP 收費器**）裝落 OMSI 2 嘅巴士度，真係超級煩：要手動抄幾百個檔案、改一大堆睇唔明嘅 `.cfg` / `.bus` 文字檔，仲要用 Blender 逐粒 3D 模型搬位。

**呢個工具就好似一個機械人幫手，2 秒內幫你自動做晒全部嘢！**

- **唔需要**裝 Blender。
- **唔需要**自己手動改任何文字檔。
- 安裝時會自動備份有記錄嘅檔案。想復原就用「還原備份」。

---

## 開始之前你需要準備乜？

1. **Windows x64** 用戶可以[下載獨立版 EXE](https://github.com/lmaodick1239/omsi-ddu-bcp-installer/releases/latest/download/OMSI-DDU-BCP-Installer.exe)。只有用原始碼執行先需要 Python 3。
   - **Windows：** 去 https://www.python.org/downloads/ 下載安裝。**超重要：** 安裝嗰陣一定要剔選最下面嘅 **「Add Python to PATH」**！
   - **Linux / Mac：** 請安裝支援 Tk 嘅 Python 3。Debian 同 Ubuntu 用戶亦要安裝 `python3-tk`。
2. **`DDU_BCP_Remake_V.1.zip`** 原檔或者已解壓嘅模組資料夾。
3. 你想升級嗰架巴士嘅資料夾（喺 `OMSI 2\Vehicles\` 入面）。
   - *（注意：架巴士本身要已經有舊款九巴八達通機，機械人先知道新機要擺喺邊個位！）*

---

## 圖形介面安裝教學

![八達通安裝工具嘅繁體中文介面](docs/installer_zh.png)

Windows 發行版已包含執行程式所需嘅元件，模組同巴士就要另外準備。如果架車已經裝咗重製版，升級前請先還原上次嘅備份，等工具可以用舊螢幕對位。如果撳 **Code → Download ZIP** 下載原始碼，請解壓成個資料夾，將 `assets` 資料夾同兩個 Python 檔案放埋一齊。

1. Windows 用戶雙擊 **`OMSI-DDU-BCP-Installer.exe`**。如果用原始碼執行，Windows 用戶可以執行 `python installer_gui.pyw`，macOS 或 Linux 用戶執行 `python3 installer_gui.pyw`。撳右邊嘅「繁體中文」就可以轉語言。
2. 喺「模組套件」按「ZIP…」直接開啟模組壓縮檔，或者按「資料夾…」揀已解壓嘅模組。再揀 `OMSI 2\Vehicles` 入面嘅「巴士資料夾」。想指定 `.bus` 檔案、OMSI 主資料夾、B7RLE 音效、支架、縮放、引擎設定或亮度，可以打開「進階設定」。
3. 撳「預覽」檢查設定，唔會更改任何檔案。關閉 OMSI，再撳「安裝」。工具會先檢查一次，等你確認目標資料夾先寫入檔案。

如果驗證失敗，請睇操作記錄。「複製記錄」會連本機路徑一齊複製。「還原備份」會自動填入今次安裝嘅備份路徑，亦可以喺巴士資料夾揀可信嘅 `_ddu_bcp_backup_…` 資料夾。確認前請核對目標。還原會覆寫清單內嘅檔案，同埋刪除安裝時新增嘅檔案，之後嘅修改會遺失。由 1.1.0 版開始，備份清單亦會記錄共用嘅螢幕貼圖、目的地圖片同字型。如果同一個 Vehicles 資料夾內有其他巴士使用 `Script/ddu_pos.osc`，還原時會保留呢啲共用檔案。

工具支援新版 `GX7767Electronics` 共用貼圖同舊版 `Texture/newddu`。如果某個選單只提供英文貼圖，就會用英文顯示。`resources/` 內嘅額外素材會保留喺壓縮檔入面。

## 另一個方法：用指令安裝

### 打開指令視窗
- **Windows：** 打開你啱啱解壓出嚟嘅資料夾，撳最頂嘅路徑列，打 `cmd`，然後按 **Enter**。
- **Linux：** 喺資料夾入面按滑鼠右鍵 → **在終端機開啟（Open in Terminal）**。

### 執行安裝指令

#### 第一下：先做「安全試跑」（完全唔會改任何檔案！）
複製下面呢行字，將兩個引號入面嘅路徑換成你電腦嘅資料夾路徑，然後按 **Enter**：

```bash
python3 install_ddu_bcp.py --mod "DDU_BCP_Remake_V.1.zip路徑" --bus "你想裝嘅巴士資料夾路徑" --dry-run
```

*（Windows 用戶：如果打 `python3` 話搵唔到，將 `python3` 改做 `python` 就得。）*

**例子（Windows）：**
```bat
python install_ddu_bcp.py --mod "C:\Users\你個名\Downloads\DDU_BCP_Remake_V.1" --bus "C:\Program Files (x86)\Steam\steamapps\common\OMSI 2\Vehicles\Volvo_B9TL_Volgren_KMB" --dry-run
```

如果最後見到 **`[DRY-RUN COMPLETE] No files were modified.`** 又冇出紅色錯誤，就代表架車 100% 支援！

#### 第二下：正式安裝！
打返**完全一樣**嘅指令，淨係刪走最後嘅 `--dry-run`：

```bash
python3 install_ddu_bcp.py --mod "DDU_BCP_Remake_V.1.zip路徑" --bus "你想裝嘅巴士資料夾路徑"
```

等大概 2 秒，見到：
```text
[VALIDATION PASSED] All static checks passed with 0 errors!
```
**搞掂！** 可以開 OMSI 2 揸車喇！

---

## 哎呀！裝完覺得怪怪哋，點樣一鍵還原？

唔使驚！機械人每次安裝前都會喺你架巴士資料夾入面自動建立一個叫 `_ddu_bcp_backup_...` 嘅備份資料夾。

安裝完成嗰陣，畫面最底會直接印出還原指令，照抄貼上再按 Enter 就得：

```bash
python3 install_ddu_bcp.py --rollback "你架巴士資料夾路徑/_ddu_bcp_backup_20261227_123456"
```

執行完之後，工具會還原備份清單內嘅檔案。

---

## 幾個小貼士

- **如果你裝落 Volvo B7RLE：** 喺指令最後加 `--b7rle`。
- **入到遊戲覺得個 Mon 太暗或者太光：** 喺指令最後加 `--emissive 1.1 --arrow-emissive 0.75`。
- **如果出現「Could not automatically locate old DDU/BCP」：** 代表架車原本冇舊款九巴八達通機，機械人搵唔到對位參考點，嗰架車就要用 Blender 手動擺位。
- **想知佢背後點樣計數同改檔？** 可以睇 [技術說明書（README2_zh.md）](README2_zh.md)。
