# OMSI 2 新九巴八達通機一鍵安裝工具（`DDU_BCP_Remake_V.1`）

🌐 **Language / 語言:** [English (Easy Guide)](README.md) | **繁體中文（超簡單教學）**  
🔧 **想睇進階技術原理？** [Technical Docs (English)](README2.md) | [技術說明書（繁體中文）](README2_zh.md)

---

## 呢個係乜嘢嚟？

平時想將新版九巴八達通機（**DDU 車長顯示器 / BCP 收費器**）裝落 OMSI 2 嘅巴士度，真係超級煩：要手動抄幾百個檔案、改一大堆睇唔明嘅 `.cfg` / `.bus` 文字檔，仲要用 Blender 逐粒 3D 模型搬位。

**呢個工具就好似一個機械人幫手，2 秒內幫你自動做晒全部嘢！**

- **唔需要**裝 Blender。
- **唔需要**自己手動改任何文字檔。
- 每次安裝前都會**自動備份**，唔滿意隨時可以**一鍵還原**，完全唔怕整壞架車！

---

## 開始之前你需要準備乜？

1. 電腦要有 **Python 3**：
   - **Windows：** 去 https://www.python.org/downloads/ 下載安裝。**超重要：** 安裝嗰陣一定要剔選最下面嘅 **「Add Python to PATH」**！
   - **Linux / Mac：** 電腦本身已經內置，唔使另外裝。
2. 已經解壓好嘅 **`DDU_BCP_Remake_V.1`** 資料夾。
3. 你想升級嗰架巴士嘅資料夾（喺 `OMSI 2\Vehicles\` 入面）。
   - *（注意：架巴士本身要已經有舊款九巴八達通機，機械人先知道新機要擺喺邊個位！）*

---

## 超簡單 3 步安裝教學

### 第 1 步：下載呢個工具
撳呢頁右上角綠色嘅 **`<> Code`** 掣 → 撳 **Download ZIP** → 解壓去任何地方（例如桌面）。

### 第 2 步：打開黑色指令視窗
- **Windows：** 打開你啱啱解壓出嚟嘅資料夾，撳最頂嘅路徑列，打 `cmd`，然後按 **Enter**。
- **Linux：** 喺資料夾入面按滑鼠右鍵 → **在終端機開啟（Open in Terminal）**。

### 第 3 步：貼上魔法指令！

#### 第一下：先做「安全試跑」（完全唔會改任何檔案！）
複製下面呢行字，將兩個引號入面嘅路徑換成你電腦嘅資料夾路徑，然後按 **Enter**：

```bash
python3 install_ddu_bcp.py --mod "DDU_BCP_Remake_V.1資料夾路徑" --bus "你想裝嘅巴士資料夾路徑" --dry-run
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
python3 install_ddu_bcp.py --mod "DDU_BCP_Remake_V.1資料夾路徑" --bus "你想裝嘅巴士資料夾路徑"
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

執行完之後，架巴士就會 **100% 變返原狀**，好似乜事都冇發生過一樣。

---

## 幾個小貼士

- **如果你裝落 Volvo B7RLE：** 喺指令最後加 `--b7rle`。
- **入到遊戲覺得個 Mon 太暗或者太光：** 喺指令最後加 `--emissive 1.1 --arrow-emissive 0.75`。
- **如果出現「Could not automatically locate old DDU/BCP」：** 代表架車原本冇舊款九巴八達通機，機械人搵唔到對位參考點，嗰架車就要用 Blender 手動擺位。
- **想知佢背後點樣計數同改檔？** 可以睇 [技術說明書（README2_zh.md）](README2_zh.md)。
