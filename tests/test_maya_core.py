import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import maya_core


class MayaCoreTests(unittest.TestCase):
    def test_load_config_requires_nonempty_api_key(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            with self.assertRaises(maya_core.MayaConfigError):
                maya_core.load_config(path)

            path.write_text(json.dumps({"gemini_api_key": "  "}), encoding="utf-8")
            with self.assertRaises(maya_core.MayaConfigError):
                maya_core.load_config(path)

    def test_load_config_reads_and_trims_api_key(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            path.write_text(
                json.dumps({"gemini_api_key": "  sample-key  "}), encoding="utf-8"
            )
            self.assertEqual(
                maya_core.load_config(path), {"gemini_api_key": "sample-key"}
            )

    def test_app_allowlist_cannot_be_extended_by_user_input(self):
        with patch.object(maya_core.sys, "platform", "win32"), patch.object(
            maya_core.subprocess, "Popen"
        ) as popen:
            maya_core.launch_app("  NOTEPAD ")
            popen.assert_called_once_with(("notepad.exe",), shell=False)
            with self.assertRaises(ValueError):
                maya_core.launch_app("powershell.exe")
            popen.assert_called_once()

    def test_installed_apps_launch_only_an_exact_start_menu_shortcut(self):
        shortcut = Path("C:/ProgramData/Microsoft/Windows/Start Menu/Programs/Google Chrome.lnk")
        with patch.object(maya_core.sys, "platform", "win32"), patch.object(
            maya_core, "_find_start_menu_shortcut", return_value=shortcut
        ), patch.object(maya_core.os, "startfile", create=True) as startfile:
            maya_core.launch_app("Google Chrome")
        startfile.assert_called_once_with(shortcut)

    def test_start_menu_lookup_requires_an_exact_shortcut_name(self):
        with tempfile.TemporaryDirectory() as directory:
            root = (
                Path(directory)
                / "Microsoft/Windows/Start Menu/Programs"
            )
            root.mkdir(parents=True)
            shortcut = root / "Google Chrome.lnk"
            shortcut.touch()
            with patch.dict(
                maya_core.os.environ,
                {"APPDATA": directory, "PROGRAMDATA": directory},
            ):
                self.assertEqual(
                    maya_core._find_start_menu_shortcut("Google Chrome"), shortcut
                )
                self.assertIsNone(maya_core._find_start_menu_shortcut("Google"))

    def test_delete_file_only_removes_selected_regular_file(self):
        with tempfile.TemporaryDirectory() as directory:
            file_path = Path(directory) / "notes.txt"
            file_path.write_text("test", encoding="utf-8")
            maya_core.delete_file(file_path)
            self.assertFalse(file_path.exists())

            with self.assertRaises(ValueError):
                maya_core.delete_file(Path(directory))

    def test_file_rename_move_and_folder_creation_are_safe(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "notes.txt"
            source.write_text("test", encoding="utf-8")
            renamed = maya_core.rename_file(source, "renamed.txt")
            self.assertEqual(renamed.name, "renamed.txt")

            destination = root / "destination"
            destination.mkdir()
            moved = maya_core.move_file(renamed, destination)
            self.assertTrue(moved.is_file())
            self.assertEqual(moved.parent, destination)

            created = maya_core.create_folder(root, "new folder")
            self.assertTrue(created.is_dir())
            with self.assertRaises(ValueError):
                maya_core.create_folder(root, "../outside")
            with self.assertRaises(ValueError):
                maya_core.create_folder(root, "CON.txt")
            with self.assertRaises(ValueError):
                maya_core.rename_file(moved, "renamed.")
            with self.assertRaises(FileExistsError):
                maya_core.move_file(moved, destination)

    def test_search_rejects_empty_query(self):
        with self.assertRaises(ValueError):
            maya_core.search_web("   ")

    def test_search_opens_a_quoted_web_query(self):
        with patch.object(maya_core.webbrowser, "open_new_tab", return_value=True) as open_tab:
            maya_core.search_web("Hindi weather")
        open_tab.assert_called_once_with(
            "https://www.google.com/search?q=Hindi+weather"
        )

    def test_volume_adjustment_clamps_and_absolute_level_is_validated(self):
        class FakeEndpoint:
            def __init__(self):
                self.level = 0.96

            def GetMasterVolumeLevelScalar(self):
                return self.level

            def SetMasterVolumeLevelScalar(self, level, _event_context):
                self.level = level

        endpoint = FakeEndpoint()
        with patch.object(maya_core, "_audio_endpoint", return_value=endpoint):
            self.assertEqual(maya_core.adjust_volume(10), 100)
            self.assertEqual(endpoint.level, 1)
            self.assertEqual(maya_core.set_volume(35), 35)
            with self.assertRaises(ValueError):
                maya_core.set_volume(101)

    def test_local_commands_are_allowlisted_and_support_search_queries(self):
        self.assertEqual(
            maya_core.parse_local_command("  OPEN NOTEPAD  "),
            maya_core.LocalCommand("open_app", "notepad"),
        )
        self.assertEqual(
            maya_core.parse_local_command("वेब पर खोजो मौसम दिल्ली"),
            maya_core.LocalCommand("web_search", "मौसम दिल्ली"),
        )
        self.assertEqual(
            maya_core.parse_local_command("कैलकुलेटर खोलो"),
            maya_core.LocalCommand("open_app", "calculator"),
        )
        self.assertEqual(
            maya_core.parse_local_command("डाउनलोड खोलो"),
            maya_core.LocalCommand("open_folder", "downloads"),
        )
        self.assertEqual(
            maya_core.parse_local_command("set volume to 40"),
            maya_core.LocalCommand("set_volume", "40"),
        )
        self.assertEqual(
            maya_core.parse_local_command("आवाज़ 55 प्रतिशत"),
            maya_core.LocalCommand("set_volume", "55"),
        )
        self.assertEqual(
            maya_core.parse_local_command("ब्राइटनेस ४० प्रतिशत"),
            maya_core.LocalCommand("set_brightness", "40"),
        )
        self.assertEqual(
            maya_core.parse_local_command("क्रोम खोलो"),
            maya_core.LocalCommand("open_app", "Google Chrome"),
        )
        self.assertEqual(
            maya_core.parse_local_command("सुनना बंद करो"),
            maya_core.LocalCommand("stop_listening"),
        )
        self.assertIsNone(maya_core.parse_local_command("set volume to 101"))
        self.assertIsNone(
            maya_core.parse_local_command("open notepad and run a shell command")
        )
        self.assertIsNone(maya_core.parse_local_command("search web for"))


if __name__ == "__main__":
    unittest.main()
