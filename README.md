# Easy Octopus Machine Installer for OMSI 2 (`DDU_BCP_Remake_V.1`)

🌐 **Language / 語言:** **English (Easy Guide)** | [繁體中文（超簡單教學）](README_zh.md)  
🔧 **Want the nerdy technical details?** [Technical Docs (English)](README2.md) | [技術說明書（繁體中文）](README2_zh.md)

---

## What is this?

Normally, putting the new KMB Octopus machine (**DDU / BCP**) into an OMSI 2 bus is super annoying. You have to copy hundreds of files, edit scary text files, and move 3D parts around in Blender.

**This tool is a robot helper that does ALL of that for you in 2 seconds.**

- You do **NOT** need Blender.
- You do **NOT** need to edit any text files by hand.
- If you don't like the result, there is a **1-click Undo button** (it saves a backup automatically before touching anything!).

---

## What you need before starting

1. **Python 3** installed on your computer.
   - Windows: Download from https://www.python.org/downloads/ — **IMPORTANT:** tick the box **"Add Python to PATH"** before clicking Install!
   - Linux / Mac: Already installed.
2. The unzipped **`DDU_BCP_Remake_V.1`** mod folder.
3. The **bus folder** inside `OMSI 2\Vehicles\` that you want to upgrade.
   - *(Note: The bus must already have an old KMB Octopus machine on it so the robot knows where to put the new one!)*

---

## Step-by-Step Guide (Just 3 Steps!)

### Step 1: Download this tool
Click the green **`<> Code`** button at the top of this page → click **Download ZIP** → unzip it anywhere (like your Desktop).

### Step 2: Open the command box
- **On Windows:** Open the folder where you unzipped this tool, click the address bar at the top, type `cmd`, and press **Enter**.
- **On Linux:** Right-click inside the folder → **Open in Terminal**.

### Step 3: Run the magic command!

#### First, do a SAFE TEST (changes nothing!)
Copy this command, replace the two folder paths with your own, and press **Enter**:

```bash
python3 install_ddu_bcp.py --mod "PATH_TO_DDU_BCP_Remake_V.1" --bus "PATH_TO_YOUR_BUS_FOLDER" --dry-run
```

*(On Windows, if `python3` says "not found", just type `python` instead of `python3`.)*

**Example (Windows):**
```bat
python install_ddu_bcp.py --mod "C:\Users\You\Downloads\DDU_BCP_Remake_V.1" --bus "C:\Program Files (x86)\Steam\steamapps\common\OMSI 2\Vehicles\Volvo_B9TL_Volgren_KMB" --dry-run
```

If it says **`[DRY-RUN COMPLETE] No files were modified.`** with no red errors, you are good to go!

#### Now, do the REAL INSTALL!
Run the **exact same command**, just delete `--dry-run` at the end:

```bash
python3 install_ddu_bcp.py --mod "PATH_TO_DDU_BCP_Remake_V.1" --bus "PATH_TO_YOUR_BUS_FOLDER"
```

Wait 2 seconds. When you see:
```text
[VALIDATION PASSED] All static checks passed with 0 errors!
```
**YOU ARE DONE!** Open OMSI 2 and drive your bus!

---

## Oops! Something looks weird — How do I UNDO?

Don't panic! Before changing anything, the robot saved a backup folder inside your bus folder named `_ddu_bcp_backup_...`.

Look at the last lines printed when you installed — it literally gives you the exact undo command to copy and paste:

```bash
python3 install_ddu_bcp.py --rollback "PATH_TO_YOUR_BUS_FOLDER/_ddu_bcp_backup_20261227_123456"
```

Run that, and your bus goes **100% back to how it was before**.

---

## Tiny Extra Tips

- **Installing on a Volvo B7RLE?** Add `--b7rle` to the end of the command.
- **Screen looks too dark or too bright in-game?** Add `--emissive 1.1 --arrow-emissive 0.75` to the end of the command.
- **It says "Could not automatically locate old DDU/BCP"?** That means your bus doesn't have an old KMB Octopus machine for the robot to copy the position from, so that bus needs manual placement in Blender.
- **Want to know how it works under the hood?** Read [README2.md](README2.md).
