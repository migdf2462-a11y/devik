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

    def test_delete_file_only_removes_selected_regular_file(self):
        with tempfile.TemporaryDirectory() as directory:
            file_path = Path(directory) / "notes.txt"
            file_path.write_text("test", encoding="utf-8")
            maya_core.delete_file(file_path)
            self.assertFalse(file_path.exists())

            with self.assertRaises(ValueError):
                maya_core.delete_file(Path(directory))

    def test_search_rejects_empty_query(self):
        with self.assertRaises(ValueError):
            maya_core.search_web("   ")

    def test_search_opens_a_quoted_web_query(self):
        with patch.object(maya_core.webbrowser, "open_new_tab", return_value=True) as open_tab:
            maya_core.search_web("Hindi weather")
        open_tab.assert_called_once_with(
            "https://www.google.com/search?q=Hindi+weather"
        )

    def test_local_commands_are_allowlisted_and_support_search_queries(self):
        self.assertEqual(
            maya_core.parse_local_command("  OPEN NOTEPAD  "),
            maya_core.LocalCommand("open_app", "notepad"),
        )
        self.assertEqual(
            maya_core.parse_local_command("वेब पर खोजो मौसम दिल्ली"),
            maya_core.LocalCommand("web_search", "मौसम दिल्ली"),
        )
        self.assertIsNone(
            maya_core.parse_local_command("open notepad and run a shell command")
        )
        self.assertIsNone(maya_core.parse_local_command("search web for"))


if __name__ == "__main__":
    unittest.main()
