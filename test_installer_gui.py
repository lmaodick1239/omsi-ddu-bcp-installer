"""Exercise the desktop UI and real CLI against a disposable, minimal OMSI tree."""

from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import time
import tkinter as tk
from tkinter import messagebox
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from install_ddu_bcp import (
    PACK_TT_NAMES,
    decode_omsi_bytes,
    detect_old_ddu_bcp_in_model,
    encode_omsi_text,
    parse_texttextures,
    serialize_o3d,
)

GUI = runpy.run_path(str(Path(__file__).with_name("installer_gui.pyw")))


def make_vehicle(root):
    mod = root / "New mod 模組"
    vehicle = mod / "Vehicle"
    bus = root / "Vehicles" / "Test 巴士"
    for directory in [vehicle / "Model/NEWpaymentsystem", vehicle / "Texture/newddu",
                      vehicle / "Script", vehicle / "sound_MB", bus / "Model",
                      bus / "Script", bus / "Sound"]:
        directory.mkdir(parents=True)
    (bus / "Test bus.bus").write_text(
        "[model]\nModel/bus.cfg\n[sound]\nSound/bus.cfg\n[script]\n1\nScript/main.osc\n"
        "[varnamelist]\n0\n[stringvarnamelist]\n0\n[constfile]\n0\n")
    (bus / "Script/main.osc").write_text("{init}\n{end}\n{frame}\n{end}\n")
    (bus / "Sound/bus.cfg").touch()
    (bus / "Model/bus.cfg").write_text(
        "[mesh]\nddu.o3d\n[matl]\nddu_mon.tga\n[mesh]\nbcp.o3d\n[matl]\nddu_mon.tga\n")
    for filename in ("ddu.o3d", "bcp.o3d", "NEWpaymentsystem/DDUn.o3d", "NEWpaymentsystem/BCP_n.o3d"):
        target = vehicle if "/" in filename else bus
        material = "dduk_mon.tga" if "DDUn" in filename else "ddu_mon.tga"
        mesh = serialize_o3d(3, False, b"\x84\x19\x03",
                             [(u, v, 0, 0, 0, 1, u, v) for u in (0, 1) for v in (0, 1)],
                             [(0, 1, 2, 0), (1, 2, 3, 0)], [(bytes(44), material)], b"")
        (target / "Model" / filename).write_bytes(mesh)
    (vehicle / "Model/bcpddu.txt").write_text(
        "".join(f"{i}\n[texttexture]\n{name}\n" for i, name in PACK_TT_NAMES.items())
        + "**********\nBCP\n**********\n[mesh]\nNEWpaymentsystem\\BCP_n.o3d\n"
        + "".join(f"[useTextTexture]\n{i}\n" for i in PACK_TT_NAMES))
    for suffix in (".osc", "_varlist.txt", "_constfile.txt", "_stringvarlist.txt"):
        (vehicle / "Script" / ("ddu_pos" + suffix)).touch()
    (vehicle / "sound_MB/ddu for all bus part1.txt").write_text(
        "ev_Stamper\n" * 5 + "bcp_tap_error\nbcp_vol_test\nbcp_tap_login\n")
    (vehicle / "sound_MB/ddu for add bus part2 except b7rle.txt").write_text(
        "[sound]\nddu_doot1\nddu_doot2\nddu_doot3\nddu_doot4\n")
    return mod, bus


class InstallerTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.mod, self.bus = make_vehicle(Path(temp.name))
        try:
            self.app = GUI["Installer"]()
        except tk.TclError as exc:
            if "display" in str(exc):
                self.skipTest(str(exc))
            raise
        self.addCleanup(self.app.destroy)
        self.app.withdraw()
        self.app.mod.set(str(self.mod))
        self.app.bus.set(str(self.bus))

    def wait_for_result(self):
        deadline = time.monotonic() + 10
        while self.app.busy and time.monotonic() < deadline:
            self.app.update()
            time.sleep(.01)
        self.assertFalse(self.app.busy)
        return self.app.log.get("1.0", "end")

    def files(self):
        return {p: p.read_bytes() for p in self.bus.rglob("*")
                if p.is_file() and "_ddu_bcp_backup_" not in str(p)}

    @patch.object(messagebox, "askyesno", return_value=True)
    def test_preview_install_restore(self, confirm):
        before = self.files()
        self.app.preview()
        self.assertIn("[DRY-RUN COMPLETE]", self.wait_for_result())
        self.assertEqual(self.files(), before)
        self.assertFalse(list(self.bus.glob("_ddu_bcp_backup_*")))
        confirm.assert_not_called()
        self.app.preview(install=True)
        self.assertIn("[VALIDATION PASSED]", self.wait_for_result())
        self.assertNotEqual(self.files(), before)
        self.assertTrue((Path(self.app.backup.get()) / "backup_manifest.json").is_file())
        self.app.switch(True)
        self.app.rollback()
        self.assertIn("[ROLLBACK]", self.wait_for_result())
        self.assertEqual(self.files(), before)
        self.assertEqual(confirm.call_count, 2)

    @patch.object(messagebox, "askyesno", return_value=False)
    def test_cancel_install(self, confirm):
        before = self.files()
        self.app.preview(install=True)
        self.assertIn("[DRY-RUN COMPLETE]", self.wait_for_result())
        confirm.assert_called_once()
        self.assertEqual(self.files(), before)

    @patch.object(messagebox, "askyesno", return_value=True)
    def test_failed_check_blocks_install(self, confirm):
        (self.bus / "Model/bus.cfg").write_text("No screens")
        before = self.files()
        self.app.preview(install=True)
        self.assertIn("[ERROR]", self.wait_for_result())
        confirm.assert_not_called()
        self.assertEqual(self.files(), before)

    @patch.object(messagebox, "askyesno", return_value=True)
    def test_failed_validation_offers_backup(self, confirm):
        (self.mod / "Vehicle/sound_MB/ddu for all bus part1.txt").write_text("")
        self.app.preview(install=True)
        self.assertIn("[VALIDATION FAILED]", self.wait_for_result())
        self.assertIn("Validation failed", self.app.status.cget("text"))
        self.assertTrue(self.app.backup.get())

    def test_options_and_language(self):
        self.app.options = {"--omsi": str(self.bus.parent.parent), "--allow-scale": True,
                            "--b7rle": True, "--emissive": "0.75"}
        self.app.variants = ("Test bus.bus",)
        self.app.language()
        args = self.app.install_args()
        self.assertIn("--allow-scale", args)
        self.assertEqual(args[args.index("--emissive") + 1], "0.75")
        self.assertEqual(args[args.index("--bus-files") + 1], "Test bus.bus")
        self.app.preview()
        self.assertIn("[DRY-RUN COMPLETE]", self.wait_for_result())
        self.app.bus.set("")
        self.assertFalse(self.app.variants)

    def make_zip(self, prefix=""):
        archive = self.mod.with_suffix(".zip")
        with ZipFile(archive, "w") as z:
            for path in self.mod.rglob("*"):
                if path.is_file():
                    z.write(path, prefix + path.relative_to(self.mod).as_posix())
            z.writestr(prefix + "resources/extra.bmp", b"unused")
        self.app.mod.set(str(archive))

    @patch.object(messagebox, "askyesno", return_value=True)
    def test_shared_zip_and_rollback(self, confirm):
        gx = Path("GX7767Electronics")
        screens = gx / "GX7767_bcpddu"
        (self.mod / screens).mkdir(parents=True)
        (self.mod / screens / "menu_en.tga").write_bytes(b"English")
        (self.mod / "Vehicle/Script/ddu_pos.osc").write_bytes(
            br'"..\..\GX7767Electronics\GX7767_bcpddu\menu.tga"')
        (self.mod / "Vehicle/Model/NEWpaymentsystem/pos.o3d").write_bytes(b"not referenced")
        (self.mod / "Fonts").mkdir()
        (self.mod / "Fonts/display.oft").write_bytes(b"font")
        paths = [gx / "GX7767_DDUDestination" / side / "route.bmp" for side in ("Light", "Dark")]
        for rel in paths:
            for base, data in ((self.mod, b"new"), (self.bus.parent, rel.parent.name.encode())):
                (base / rel.parent).mkdir(parents=True)
                (base / rel).write_bytes(data)
        self.make_zip("wrapper/")
        self.app.preview()
        self.assertIn("[DRY-RUN COMPLETE]", self.wait_for_result())
        self.assertFalse((self.bus.parent / screens).exists())
        self.app.preview(install=True)
        self.assertIn("[VALIDATION PASSED]", self.wait_for_result())
        self.assertEqual((self.bus.parent / screens / "menu.tga").read_bytes(), b"English")
        self.assertFalse((self.bus / "Model/NEWpaymentsystem/pos.o3d").exists())
        self.assertTrue((self.bus.parent.parent / "Fonts/display.oft").exists())
        for rel in paths:
            self.assertEqual((self.bus.parent / rel).read_bytes(), b"new")
        self.app.switch(True)
        self.app.rollback()
        self.assertIn("[ROLLBACK]", self.wait_for_result())
        for rel in paths:
            self.assertEqual((self.bus.parent / rel).read_bytes(), rel.parent.name.encode())
        self.assertFalse((self.bus.parent / screens / "menu.tga").exists())

    @patch.object(messagebox, "askyesno", return_value=True)
    def test_legacy_zip_and_other_bus(self, confirm):
        legacy = Path("GX7767_DDUDestination/Light/route.bmp")
        (self.mod / legacy.parent).mkdir(parents=True)
        (self.mod / legacy).write_bytes(b"shared")
        (self.mod / "Vehicle/Texture/newddu/boot.tga").write_bytes(b"screen")
        self.make_zip()
        self.app.preview(install=True)
        self.assertIn("[VALIDATION PASSED]", self.wait_for_result())
        self.assertEqual((self.bus / "Texture/newddu/boot.tga").read_bytes(), b"screen")
        sibling = self.bus.parent / "Another/Script"
        sibling.mkdir(parents=True)
        (sibling / "ddu_pos.osc").touch()
        self.app.switch(True)
        self.app.rollback()
        self.assertIn("Keeping shared", self.wait_for_result())
        self.assertEqual((self.bus.parent / "GX7767Electronics" / legacy).read_bytes(), b"shared")
        self.assertFalse((self.bus / "Texture/newddu/boot.tga").exists())

    @patch.object(messagebox, "askyesno")
    def test_missing_shared_texture_blocks_install(self, confirm):
        (self.mod / "Vehicle/Script/ddu_pos.osc").write_bytes(
            br'"..\..\GX7767Electronics\GX7767_bcpddu\missing.tga"')
        self.make_zip()
        before = self.files()
        self.app.preview(install=True)
        self.assertIn("Missing shared display texture", self.wait_for_result())
        self.assertEqual(before, self.files())
        confirm.assert_not_called()

    def test_epay_sharing_bcp_values_not_misdetected_as_bcp(self):
        cfg = (
            "0\n[texttexture]\nddu_txt\n"
            "1\n[texttexture]\nbcp_bigprice\n"
            "2\n[texttexture]\nbcp_smallprice\n"
            "[mesh]\ndash_ddu.o3d\n[useTextTexture]\n0\n[matl_freetex]\nddu_mon.tga\nddu_monbg\n"
            "[mesh]\nepay.o3d\n[useTextTexture]\n1\n[matl_change]\nddu_mon.tga\n0\nelec_real_main\n"
            "[matl_freetex]\nddu_mon.tga\nepay_monbg\n"
            "[mesh]\ndash_bcp.o3d\n[useTextTexture]\n1\n[useTextTexture]\n2\n"
            "[matl_change]\nddu_mon.tga\n0\nelec_real_main\n[matl_freetex]\nddu_mon.tga\nbcp_monbg\n"
        )
        old_ddu, old_bcp, _ = detect_old_ddu_bcp_in_model(cfg, parse_texttextures(cfg))
        self.assertEqual(old_ddu, "dash_ddu.o3d")
        self.assertEqual(old_bcp, "dash_bcp.o3d")

    @patch.object(messagebox, "askyesno", return_value=True)
    def test_utf16_be_configs_install_and_preserve_encoding(self, confirm):
        # UTF-16 BE with BOM (including CJK comment) for .bus, model cfg, sound cfg; BOM-less UTF-16 BE for main.osc
        bus_txt = (
            "九巴測試\r\n[model]\r\nModel/bus.cfg\r\n[sound]\r\nSound/bus.cfg\r\n"
            "[script]\r\n1\r\nScript/main.osc\r\n"
            "[varnamelist]\r\n0\r\n[stringvarnamelist]\r\n0\r\n[constfile]\r\n0\r\n"
        )
        model_txt = (
            "### 九巴模型 ###\r\n"
            "[mesh]\r\nddu.o3d\r\n[matl]\r\nddu_mon.tga\r\n"
            "[mesh]\r\nbcp.o3d\r\n[matl]\r\nddu_mon.tga\r\n"
        )
        sound_txt = "### 聲音 ###\r\n"
        main_txt = "{init}\r\n{end}\r\n{frame}\r\n{end}\r\n"

        (self.bus / "Test bus.bus").write_bytes(b"\xfe\xff" + bus_txt.encode("utf-16-be"))
        (self.bus / "Model/bus.cfg").write_bytes(b"\xfe\xff" + model_txt.encode("utf-16-be"))
        (self.bus / "Sound/bus.cfg").write_bytes(b"\xfe\xff" + sound_txt.encode("utf-16-be"))
        (self.bus / "Script/main.osc").write_bytes(main_txt.encode("utf-16-be"))

        self.app.preview(install=True)
        self.assertIn("[VALIDATION PASSED]", self.wait_for_result())

        # Verify BOM and UTF-16 BE encoding (plus CJK comments) are preserved on patched files
        for rel, marker in (
            ("Test bus.bus", "九巴測試"),
            ("Model/bus.cfg", "九巴模型"),
            ("Sound/bus.cfg", "聲音"),
        ):
            raw = (self.bus / rel).read_bytes()
            self.assertTrue(raw.startswith(b"\xfe\xff"), f"{rel} lost UTF-16 BE BOM")
            decoded, enc = decode_omsi_bytes(raw)
            self.assertEqual(enc, "utf-16-be-bom")
            self.assertIn(marker, decoded)

        main_raw = (self.bus / "Script/main.osc").read_bytes()
        self.assertFalse(main_raw.startswith(b"\xfe\xff"))
        main_dec, main_enc = decode_omsi_bytes(main_raw)
        self.assertEqual(main_enc, "utf-16-be")
        self.assertIn("(M.L.ddu_init)", main_dec)
        self.assertIn("(M.L.ddu_frame)", main_dec)
        self.assertEqual(encode_omsi_text("abc", "utf-16-be-bom"), b"\xfe\xff\x00a\x00b\x00c")


if __name__ == "__main__":
    unittest.main()
