"""Safe, explicit operating-system helpers for Maya AI."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote_plus


APP_DIRECTORY = (
    Path(sys.executable).resolve().parent
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent
)
CONFIG_PATH = APP_DIRECTORY / "config.json"
APP_COMMANDS: dict[str, tuple[str, ...]] = {
    "notepad": ("notepad.exe",),
    "calculator": ("calc.exe",),
    "paint": ("mspaint.exe",),
    "file explorer": ("explorer.exe",),
}
DIRECT_COMMANDS = {
    "open notepad": ("open_app", "notepad"),
    "open calculator": ("open_app", "calculator"),
    "open paint": ("open_app", "paint"),
    "open file explorer": ("open_app", "file explorer"),
    "notepad kholo": ("open_app", "notepad"),
    "कैलकुलेटर खोलो": ("open_app", "calculator"),
    "नोटपैड खोलो": ("open_app", "notepad"),
    "पेंट खोलो": ("open_app", "paint"),
    "फाइल एक्सप्लोरर खोलो": ("open_app", "file explorer"),
    "volume up": ("volume", "10"),
    "volume down": ("volume", "-10"),
    "आवाज़ बढ़ाओ": ("volume", "10"),
    "आवाज बढ़ाओ": ("volume", "10"),
    "आवाज़ कम करो": ("volume", "-10"),
    "आवाज कम करो": ("volume", "-10"),
    "brightness up": ("brightness", "10"),
    "brightness down": ("brightness", "-10"),
    "ब्राइटनेस बढ़ाओ": ("brightness", "10"),
    "ब्राइटनेस कम करो": ("brightness", "-10"),
    "open file": ("open_file", ""),
    "फाइल खोलो": ("open_file", ""),
    "फ़ाइल खोलो": ("open_file", ""),
    "delete file": ("delete_file", ""),
    "फाइल डिलीट करो": ("delete_file", ""),
    "फ़ाइल डिलीट करो": ("delete_file", ""),
}


class MayaConfigError(ValueError):
    """Raised when the local Gemini configuration is missing or invalid."""


@dataclass(frozen=True)
class LocalCommand:
    action: str
    argument: str = ""


def parse_local_command(text: str) -> LocalCommand | None:
    """Recognize only explicit, allowlisted commands; never parse model output."""
    normalized = text.strip().casefold()
    direct = DIRECT_COMMANDS.get(normalized)
    if direct:
        return LocalCommand(*direct)
    for prefix in ("search web for ", "वेब पर खोजो ", "वेब पर खोजें "):
        if normalized.startswith(prefix):
            query = text.strip()[len(prefix):].strip()
            return LocalCommand("web_search", query) if query else None
    return None


def load_config(path: Path = CONFIG_PATH) -> dict[str, str]:
    try:
        contents = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise MayaConfigError(
            "config.json is missing. Copy config.example.json to config.json "
            "and add your Gemini API key."
        ) from exc
    except json.JSONDecodeError as exc:
        raise MayaConfigError("config.json must contain valid JSON.") from exc

    api_key = contents.get("gemini_api_key") if isinstance(contents, dict) else None
    if not isinstance(api_key, str) or not api_key.strip():
        raise MayaConfigError("Set a non-empty gemini_api_key in config.json.")
    return {"gemini_api_key": api_key.strip()}


def launch_app(name: str) -> None:
    """Launch one of the explicitly supported Windows applications."""
    app = name.strip().casefold()
    command = APP_COMMANDS.get(app)
    if command is None:
        raise ValueError(f"Unsupported app: {name}")
    if sys.platform != "win32":
        raise OSError("Opening Windows apps is only available on Windows.")
    subprocess.Popen(command, shell=False)


def search_web(query: str) -> None:
    query = query.strip()
    if not query:
        raise ValueError("Enter a search query.")
    if not webbrowser.open_new_tab(
        f"https://www.google.com/search?q={quote_plus(query)}"
    ):
        raise OSError("Could not open a web browser.")


def adjust_volume(delta: int) -> int:
    """Change the Windows master volume by percentage points; return new level."""
    if sys.platform != "win32":
        raise OSError("Volume controls are only available on Windows.")
    if delta not in {-10, 10}:
        raise ValueError("Volume can only be adjusted in 10% increments.")

    try:
        from ctypes import POINTER, cast

        from comtypes import CLSCTX_ALL, COMError
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
    except ImportError as exc:
        raise OSError("Install the requirements to enable volume controls.") from exc

    try:
        device = AudioUtilities.GetSpeakers()
        interface = device.Activate(
            IAudioEndpointVolume._iid_, CLSCTX_ALL, None
        )
        endpoint = cast(interface, POINTER(IAudioEndpointVolume))
        level = round(endpoint.GetMasterVolumeLevelScalar() * 100)
        new_level = max(0, min(100, level + delta))
        endpoint.SetMasterVolumeLevelScalar(new_level / 100, None)
        return new_level
    except COMError as exc:
        raise OSError("Windows could not adjust the master volume.") from exc


def adjust_brightness(delta: int) -> int:
    """Change display brightness by 10 points, keeping it between 10 and 100."""
    if sys.platform != "win32":
        raise OSError("Brightness controls are only available on Windows.")
    if delta not in {-10, 10}:
        raise ValueError("Brightness can only be adjusted in 10% increments.")
    import screen_brightness_control

    levels = screen_brightness_control.get_brightness()
    if not levels:
        raise OSError("No adjustable display brightness was found.")
    new_level = max(10, min(100, int(levels[0]) + delta))
    screen_brightness_control.set_brightness(new_level)
    return new_level


def open_file(path: Path) -> None:
    """Open one user-selected file with its registered Windows application."""
    if sys.platform != "win32":
        raise OSError("Opening files is only available on Windows.")
    if not path.is_file():
        raise ValueError("Select an existing file, not a folder.")
    os.startfile(path)  # type: ignore[attr-defined]


def delete_file(path: Path) -> None:
    """Delete one explicitly selected regular file; directories are never removed."""
    if not path.is_file() or path.is_symlink():
        raise ValueError("Only a regular file can be deleted.")
    path.unlink()
