# Easy Octopus Machine Installer for OMSI 2 (`DDU_BCP_Remake_V.1`)

🌐 **Language / 語言:** **English (Easy Guide)** | [繁體中文（超簡單教學）](README_zh.md)  
🔧 **Want the nerdy technical details?** [Technical Docs (English)](README2.md) | [技術說明書（繁體中文）](README2_zh.md)

---

## What is this?

Normally, putting the new KMB Octopus machine (**DDU / BCP**) into an OMSI 2 bus is super annoying. You have to copy hundreds of files, edit scary text files, and move 3D parts around in Blender.

**This tool is a robot helper that does ALL of that for you in 2 seconds.**

- You do **NOT** need Blender.
- You do **NOT** need to edit any text files by hand.
- The installer backs up the files it tracks. Use **Restore backup** to undo the installation.

---

## What you need before starting

1. **Windows x64** users can [download the standalone EXE](https://github.com/lmaodick1239/omsi-ddu-bcp-installer/releases/latest/download/OMSI-DDU-BCP-Installer.exe). Only the source version needs Python 3.
   - Windows: Download from https://www.python.org/downloads/ — **IMPORTANT:** tick the box **"Add Python to PATH"** before clicking Install!
   - Linux / Mac: Install Python 3 with Tk support. On Debian and Ubuntu the GUI also needs `python3-tk`.
2. Your **`DDU_BCP_Remake_V.1.zip`** or an extracted copy of the mod.
3. The **bus folder** inside `OMSI 2\Vehicles\` that you want to upgrade.
   - *(Note: The bus must already have an old KMB Octopus machine on it so the robot knows where to put the new one!)*

---

## Desktop app

![Desktop installer with mod and bus folder pickers](docs/installer.png)

The Windows release includes the app and its dependencies. Supply your own mod ZIP and bus. If the bus already has the remake installed, restore its original backup before upgrading so the installer can locate the old screens. If you downloaded the source using **Code → Download ZIP**, extract it and keep the `assets` folder and both Python files together.

1. On Windows, double-click **`OMSI-DDU-BCP-Installer.exe`**. To run from source, use `python installer_gui.pyw` on Windows or `python3 installer_gui.pyw` on macOS and Linux.
2. Under **Mod package**, use **ZIP…** to open the mod archive directly or **Folder…** to select an extracted copy. Choose the **Bus folder** inside `OMSI 2\Vehicles`. Open **Advanced settings** for individual `.bus` files, a custom OMSI root, B7RLE sound, mounting brackets, scaling, engine interlock or brightness.
3. Click **Preview** to check the setup without writing files. Close OMSI, click **Install**, review the target and confirm. Install runs its own check before asking for confirmation.

If validation fails, review the activity log. **Copy log** copies the installer output, including local folder paths. **Restore backup** fills in the backup from this session, or you can choose a trusted `_ddu_bcp_backup_…` folder inside the bus folder. Check the destination before confirming. Restore replaces tracked files and removes files added by that install, so later edits to those files will be lost. Version 1.1.0 also tracks shared display textures, destination images and fonts. Restore keeps these files in place if another bus in the same Vehicles folder has `Script/ddu_pos.osc`.

The installer reads both the shared `GX7767Electronics` layout and the older `Texture/newddu` layout. If a menu texture is missing and only its English version is available, that menu appears in English. Files in `resources/` are optional and stay in the archive.

## Command-line alternative

### Open the command box
- **On Windows:** Open the folder where you unzipped this tool, click the address bar at the top, type `cmd`, and press **Enter**.
- **On Linux:** Right-click inside the folder → **Open in Terminal**.

### Run the installer

#### First, do a SAFE TEST (changes nothing!)
Replace the mod ZIP and bus paths with your own. You can also pass an extracted folder to `--mod`.

```bash
python3 install_ddu_bcp.py --mod "PATH_TO_DDU_BCP_Remake_V.1.zip" --bus "PATH_TO_YOUR_BUS_FOLDER" --dry-run
```

*(On Windows, if `python3` says "not found", just type `python` instead of `python3`.)*

**Example (Windows):**
```bat
python install_ddu_bcp.py --mod "C:\Users\You\Downloads\DDU_BCP_Remake_V.1.zip" --bus "C:\Program Files (x86)\Steam\steamapps\common\OMSI 2\Vehicles\Volvo_B9TL_Volgren_KMB" --dry-run
```

If it says **`[DRY-RUN COMPLETE] No files were modified.`** with no red errors, you are good to go!

#### Now, do the REAL INSTALL!
Run the **exact same command**, just delete `--dry-run` at the end:

```bash
python3 install_ddu_bcp.py --mod "PATH_TO_DDU_BCP_Remake_V.1.zip" --bus "PATH_TO_YOUR_BUS_FOLDER"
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

This restores the files recorded in the backup manifest.

---

## Tiny Extra Tips

- **Installing on a Volvo B7RLE?** Add `--b7rle` to the end of the command.
- **Screen looks too dark or too bright in-game?** Add `--emissive 1.1 --arrow-emissive 0.75` to the end of the command.
- **It says "Could not automatically locate old DDU/BCP"?** That means your bus doesn't have an old KMB Octopus machine for the robot to copy the position from, so that bus needs manual placement in Blender.
- **Want to know how it works under the hood?** Read [README2.md](README2.md).
