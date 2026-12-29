"""Safe, explicit operating-system helpers for Maya AI."""

from __future__ import annotations

import json
import os
import re
import shutil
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
    "task manager": ("taskmgr.exe",),
    "snipping tool": ("snippingtool.exe",),
}
APP_ALIASES = {
    "notepad": "notepad",
    "नोटपैड": "notepad",
    "calculator": "calculator",
    "calc": "calculator",
    "कैलकुलेटर": "calculator",
    "paint": "paint",
    "पेंट": "paint",
    "file explorer": "file explorer",
    "explorer": "file explorer",
    "फाइल एक्सप्लोरर": "file explorer",
    "फ़ाइल एक्सप्लोरर": "file explorer",
    "task manager": "task manager",
    "टास्क मैनेजर": "task manager",
    "snipping tool": "snipping tool",
    "स्निपिंग टूल": "snipping tool",
    "chrome": "Google Chrome",
    "google chrome": "Google Chrome",
    "क्रोम": "Google Chrome",
    "माइक्रोसॉफ्ट एज": "Microsoft Edge",
    "microsoft edge": "Microsoft Edge",
    "edge": "Microsoft Edge",
    "firefox": "Firefox",
    "फायरफॉक्स": "Firefox",
    "visual studio code": "Visual Studio Code",
    "vs code": "Visual Studio Code",
    "word": "Word",
    "excel": "Excel",
    "powerpoint": "PowerPoint",
    "spotify": "Spotify",
    "व्हाट्सएप": "WhatsApp",
    "whatsapp": "WhatsApp",
    "browser": "browser",
    "ब्राउज़र": "browser",
    "settings": "settings",
    "सेटिंग्स": "settings",
}
FOLDER_ALIASES = {
    "downloads": "downloads",
    "download folder": "downloads",
    "डाउनलोड": "downloads",
    "डाउनलोड फोल्डर": "downloads",
    "documents": "documents",
    "documents folder": "documents",
    "दस्तावेज़": "documents",
    "desktop": "desktop",
    "डेस्कटॉप": "desktop",
}
DIRECT_COMMANDS = {
    "volume up": ("volume", "10"),
    "increase volume": ("volume", "10"),
    "volume down": ("volume", "-10"),
    "decrease volume": ("volume", "-10"),
    "mute": ("mute", ""),
    "unmute": ("unmute", ""),
    "आवाज़ बढ़ाओ": ("volume", "10"),
    "आवाज बढ़ाओ": ("volume", "10"),
    "वॉल्यूम बढ़ाओ": ("volume", "10"),
    "आवाज़ कम करो": ("volume", "-10"),
    "आवाज कम करो": ("volume", "-10"),
    "वॉल्यूम कम करो": ("volume", "-10"),
    "आवाज़ बंद करो": ("mute", ""),
    "आवाज बंद करो": ("mute", ""),
    "आवाज़ चालू करो": ("unmute", ""),
    "आवाज चालू करो": ("unmute", ""),
    "brightness up": ("brightness", "10"),
    "increase brightness": ("brightness", "10"),
    "brightness down": ("brightness", "-10"),
    "decrease brightness": ("brightness", "-10"),
    "ब्राइटनेस बढ़ाओ": ("brightness", "10"),
    "ब्राइटनेस कम करो": ("brightness", "-10"),
    "lock computer": ("lock", ""),
    "lock pc": ("lock", ""),
    "कंप्यूटर लॉक करो": ("lock", ""),
    "पीसी लॉक करो": ("lock", ""),
    "stop listening": ("stop_listening", ""),
    "stop microphone": ("stop_listening", ""),
    "सुनना बंद करो": ("stop_listening", ""),
    "open file": ("open_file", ""),
    "फाइल खोलो": ("open_file", ""),
    "फ़ाइल खोलो": ("open_file", ""),
    "delete file": ("delete_file", ""),
    "फाइल डिलीट करो": ("delete_file", ""),
    "फ़ाइल डिलीट करो": ("delete_file", ""),
    "फाइल हटाओ": ("delete_file", ""),
    "फ़ाइल हटाओ": ("delete_file", ""),
    "rename file": ("rename_file", ""),
    "फाइल का नाम बदलो": ("rename_file", ""),
    "move file": ("move_file", ""),
    "फाइल ले जाओ": ("move_file", ""),
    "create folder": ("create_folder", ""),
    "फोल्डर बनाओ": ("create_folder", ""),
    "फ़ोल्डर बनाओ": ("create_folder", ""),
}


class MayaConfigError(ValueError):
    """Raised when the local Gemini configuration is missing or invalid."""


@dataclass(frozen=True)
class LocalCommand:
    action: str
    argument: str = ""


def parse_local_command(text: str) -> LocalCommand | None:
    """Recognize only explicit, allowlisted commands; never parse model output."""
    normalized = text.strip().casefold().translate(
        str.maketrans("०१२३४५६७८९", "0123456789")
    )
    direct = DIRECT_COMMANDS.get(normalized)
    if direct:
        return LocalCommand(*direct)
    for prefix in (
        "search web for ",
        "search for ",
        "google ",
        "वेब पर खोजो ",
        "वेब पर खोजें ",
        "इंटरनेट पर खोजो ",
        "गूगल पर सर्च करो ",
        "गूगल पर खोजो ",
        "गूगल पर खोजें ",
    ):
        if normalized.startswith(prefix):
            query = text.strip()[len(prefix):].strip()
            return LocalCommand("web_search", query) if query else None
    percent = re.fullmatch(
        r"(?:set )?(volume|brightness)(?: to)? (\d{1,3})%?",
        normalized,
    )
    if percent:
        level = int(percent.group(2))
        if 0 <= level <= 100:
            return LocalCommand(f"set_{percent.group(1)}", str(level))
        return None
    hindi_percent = re.fullmatch(
        r"(?:आवाज़|आवाज|वॉल्यूम|ब्राइटनेस) (\d{1,3})(?: प्रतिशत)?",
        normalized,
    )
    if hindi_percent and int(hindi_percent.group(1)) <= 100:
        action = "set_brightness" if normalized.startswith("ब्राइटनेस") else "set_volume"
        return LocalCommand(action, hindi_percent.group(1))

    for prefix in ("open ", "start ", "launch ", "खोलो "):
        if normalized.startswith(prefix):
            target = normalized[len(prefix):].strip()
            app = APP_ALIASES.get(target)
            if app:
                return LocalCommand("open_app", app)
            folder = FOLDER_ALIASES.get(target)
            if folder:
                return LocalCommand("open_folder", folder)
            if target and len(target) <= 64 and not any(
                character in target for character in '<>:"/\\|?*'
            ) and not re.search(r"\b(?:and|then|run|execute|powershell|cmd)\b", target):
                return LocalCommand("open_app", target)
    if normalized in FOLDER_ALIASES:
        return LocalCommand("open_folder", FOLDER_ALIASES[normalized])
    for suffix in (" kholo", " khol do", " खोलो", " खोल दो"):
        if normalized.endswith(suffix):
            target = normalized[:-len(suffix)].strip()
            app = APP_ALIASES.get(target)
            if app:
                return LocalCommand("open_app", app)
            folder = FOLDER_ALIASES.get(target)
            if folder:
                return LocalCommand("open_folder", folder)
            if target and len(target) <= 64 and not any(
                character in target for character in '<>:"/\\|?*'
            ) and not re.search(r"\b(?:and|then|run|execute|powershell|cmd)\b", target):
                return LocalCommand("open_app", target)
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
    """Launch a built-in app or an exact Windows Start Menu shortcut match."""
    app_name = APP_ALIASES.get(name.strip().casefold(), name.strip())
    app = app_name.casefold()
    if app == "browser":
        open_browser()
        return
    if app == "settings":
        open_settings()
        return
    command = APP_COMMANDS.get(app)
    if sys.platform != "win32":
        raise OSError("Opening Windows apps is only available on Windows.")
    if command is not None:
        subprocess.Popen(command, shell=False)
        return
    shortcut = _find_start_menu_shortcut(app_name)
    if shortcut is None:
        raise ValueError(f"No installed Start Menu app named {app_name!r} was found.")
    os.startfile(shortcut)  # type: ignore[attr-defined]


def open_browser() -> None:
    if not webbrowser.open_new_tab("about:blank"):
        raise OSError("Could not open the default web browser.")


def open_settings() -> None:
    if sys.platform != "win32":
        raise OSError("Windows Settings is only available on Windows.")
    os.startfile("ms-settings:")  # type: ignore[attr-defined]


def _find_start_menu_shortcut(name: str) -> Path | None:
    target = name.strip()
    if not target or Path(target).name != target:
        return None
    roots = (
        Path(os.environ.get("APPDATA", ""))
        / "Microsoft/Windows/Start Menu/Programs",
        Path(os.environ.get("PROGRAMDATA", ""))
        / "Microsoft/Windows/Start Menu/Programs",
    )
    for root in roots:
        if not root.is_dir():
            continue
        for shortcut in root.rglob("*.lnk"):
            if shortcut.stem.casefold() == target.casefold():
                return shortcut
    return None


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
    if delta not in {-10, 10}:
        raise ValueError("Volume can only be adjusted in 10% increments.")
    return set_volume(max(0, min(100, get_volume() + delta)))


def _audio_endpoint():
    if sys.platform != "win32":
        raise OSError("Volume controls are only available on Windows.")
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
        return cast(interface, POINTER(IAudioEndpointVolume))
    except COMError as exc:
        raise OSError("Windows could not access the master volume.") from exc


def get_volume() -> int:
    return round(_audio_endpoint().GetMasterVolumeLevelScalar() * 100)


def set_volume(level: int) -> int:
    if not 0 <= level <= 100:
        raise ValueError("Volume must be between 0 and 100.")
    endpoint = _audio_endpoint()
    try:
        endpoint.SetMasterVolumeLevelScalar(level / 100, None)
    except Exception as exc:
        raise OSError("Windows could not set the master volume.") from exc
    return level


def set_muted(muted: bool) -> None:
    endpoint = _audio_endpoint()
    try:
        endpoint.SetMute(muted, None)
    except Exception as exc:
        raise OSError("Windows could not change mute state.") from exc


def get_muted() -> bool:
    try:
        return bool(_audio_endpoint().GetMute())
    except Exception as exc:
        raise OSError("Windows could not read mute state.") from exc


def toggle_mute() -> bool:
    muted = not get_muted()
    set_muted(muted)
    return muted


def lock_computer() -> None:
    if sys.platform != "win32":
        raise OSError("Locking the computer is only available on Windows.")
    import ctypes

    if not ctypes.windll.user32.LockWorkStation():
        raise OSError("Windows could not lock the computer.")


def adjust_brightness(delta: int) -> int:
    """Change display brightness by 10 points, keeping it between 10 and 100."""
    if sys.platform != "win32":
        raise OSError("Brightness controls are only available on Windows.")
    if delta not in {-10, 10}:
        raise ValueError("Brightness can only be adjusted in 10% increments.")
    try:
        import screen_brightness_control
    except ImportError as exc:
        raise OSError("Install the requirements to enable brightness controls.") from exc

    try:
        levels = screen_brightness_control.get_brightness()
    except Exception as exc:
        raise OSError(f"Windows could not read display brightness: {exc}") from exc
    if not levels:
        raise OSError("No adjustable display brightness was found.")
    new_level = max(10, min(100, int(levels[0]) + delta))
    return set_brightness(new_level)


def set_brightness(level: int) -> int:
    if sys.platform != "win32":
        raise OSError("Brightness controls are only available on Windows.")
    if not 0 <= level <= 100:
        raise ValueError("Brightness must be between 0 and 100.")
    try:
        import screen_brightness_control
    except ImportError as exc:
        raise OSError("Install the requirements to enable brightness controls.") from exc
    try:
        screen_brightness_control.set_brightness(level)
    except Exception as exc:
        raise OSError(f"Windows could not set display brightness: {exc}") from exc
    return level


def open_file(path: Path) -> None:
    """Open one user-selected file with its registered Windows application."""
    if sys.platform != "win32":
        raise OSError("Opening files is only available on Windows.")
    if not path.is_file():
        raise ValueError("Select an existing file, not a folder.")
    os.startfile(path)  # type: ignore[attr-defined]


def open_folder(path: Path) -> None:
    if sys.platform != "win32":
        raise OSError("Opening folders is only available on Windows.")
    if not path.is_dir():
        raise ValueError("Select an existing folder.")
    os.startfile(path)  # type: ignore[attr-defined]


def get_known_folder(name: str) -> Path:
    folders = {
        "downloads": Path.home() / "Downloads",
        "documents": Path.home() / "Documents",
        "desktop": Path.home() / "Desktop",
    }
    try:
        path = folders[name]
    except KeyError as exc:
        raise ValueError(f"Unsupported folder: {name}") from exc
    if not path.is_dir():
        raise OSError(f"The {name} folder does not exist.")
    return path


def delete_file(path: Path) -> None:
    """Delete one explicitly selected regular file; directories are never removed."""
    if not path.is_file() or path.is_symlink():
        raise ValueError("Only a regular file can be deleted.")
    path.unlink()


def _regular_file(path: Path) -> None:
    if not path.is_file() or path.is_symlink():
        raise ValueError("Select an existing regular file.")


def _safe_filename(name: str) -> str:
    name = name.strip()
    if not name or name in {".", ".."} or Path(name).name != name:
        raise ValueError("Enter a simple file or folder name without a path.")
    if any(character in name for character in '<>:"/\\|?*'):
        raise ValueError("The name contains characters Windows does not allow.")
    if name.endswith((".", " ")):
        raise ValueError("File and folder names cannot end in a period or space.")
    reserved = {"con", "prn", "aux", "nul"}
    reserved.update(f"com{number}" for number in range(1, 10))
    reserved.update(f"lpt{number}" for number in range(1, 10))
    if name.split(".", maxsplit=1)[0].casefold() in reserved:
        raise ValueError("That name is reserved by Windows.")
    return name


def rename_file(path: Path, new_name: str) -> Path:
    _regular_file(path)
    destination = path.with_name(_safe_filename(new_name))
    if destination.exists():
        raise FileExistsError(f"A file named {destination.name} already exists.")
    return path.rename(destination)


def move_file(path: Path, destination_directory: Path) -> Path:
    _regular_file(path)
    if not destination_directory.is_dir():
        raise ValueError("Choose an existing destination folder.")
    destination = destination_directory / path.name
    if destination.exists():
        raise FileExistsError(f"A file named {path.name} already exists there.")
    return Path(shutil.move(str(path), str(destination)))


def create_folder(parent: Path, name: str) -> Path:
    if not parent.is_dir():
        raise ValueError("Choose an existing parent folder.")
    destination = parent / _safe_filename(name)
    destination.mkdir()
    return destination
