"""Maya AI Windows desktop assistant."""

from __future__ import annotations

import asyncio
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path
from tkinter import TclError, filedialog, messagebox, simpledialog

import customtkinter as ctk

from maya_core import (
    APP_COMMANDS,
    LocalCommand,
    MayaConfigError,
    adjust_brightness,
    adjust_volume,
    create_folder,
    delete_file,
    get_known_folder,
    launch_app,
    load_config,
    lock_computer,
    move_file,
    open_file,
    open_folder,
    parse_local_command,
    rename_file,
    search_web,
    set_brightness,
    set_volume,
    toggle_mute,
)


VOICE_BY_LANGUAGE = {
    "English": ("en-US", "en-US-JennyNeural"),
    "हिन्दी": ("hi-IN", "hi-IN-SwaraNeural"),
}

TOOL_DECLARATIONS = [
    {
        "name": "launch_app",
        "description": (
            "Open an installed Windows app by its Start Menu name. Never pass a "
            "command line, path, or arguments."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {"app_name": {"type": "STRING"}},
            "required": ["app_name"],
        },
    },
    {
        "name": "search_web",
        "description": "Search Google for the user's query in the default browser.",
        "parameters": {
            "type": "OBJECT",
            "properties": {"query": {"type": "STRING"}},
            "required": ["query"],
        },
    },
    {
        "name": "set_volume",
        "description": "Set Windows master volume to an exact percentage.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "level": {"type": "INTEGER", "minimum": 0, "maximum": 100}
            },
            "required": ["level"],
        },
    },
    {
        "name": "adjust_volume",
        "description": "Increase or decrease Windows volume by 10 percentage points.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "direction": {"type": "STRING", "enum": ["up", "down"]}
            },
            "required": ["direction"],
        },
    },
    {
        "name": "mute_audio",
        "description": "Mute or unmute Windows master audio.",
        "parameters": {
            "type": "OBJECT",
            "properties": {"muted": {"type": "BOOLEAN"}},
            "required": ["muted"],
        },
    },
    {
        "name": "set_brightness",
        "description": "Set display brightness to an exact percentage.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "level": {"type": "INTEGER", "minimum": 0, "maximum": 100}
            },
            "required": ["level"],
        },
    },
    {
        "name": "adjust_brightness",
        "description": "Increase or decrease display brightness by 10 points.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "direction": {"type": "STRING", "enum": ["up", "down"]}
            },
            "required": ["direction"],
        },
    },
    {
        "name": "open_folder",
        "description": "Open a standard user folder in File Explorer.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "folder": {
                    "type": "STRING",
                    "enum": ["downloads", "documents", "desktop"],
                }
            },
            "required": ["folder"],
        },
    },
    {
        "name": "open_file",
        "description": "Show a file picker so the user can choose a file to open.",
        "parameters": {"type": "OBJECT", "properties": {}},
    },
    {
        "name": "delete_file",
        "description": (
            "Show a file picker and ask the user to confirm before permanently "
            "deleting the selected regular file."
        ),
        "parameters": {"type": "OBJECT", "properties": {}},
    },
    {
        "name": "rename_file",
        "description": "Let the user choose a file and enter its new name.",
        "parameters": {"type": "OBJECT", "properties": {}},
    },
    {
        "name": "move_file",
        "description": "Let the user choose a file and a destination folder.",
        "parameters": {"type": "OBJECT", "properties": {}},
    },
    {
        "name": "create_folder",
        "description": "Let the user select a parent folder and enter a new folder name.",
        "parameters": {"type": "OBJECT", "properties": {}},
    },
    {
        "name": "lock_computer",
        "description": "Lock the Windows computer immediately when explicitly asked.",
        "parameters": {"type": "OBJECT", "properties": {}},
    },
]


class MayaAI(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Maya AI")
        self.geometry("1120x760")
        self.minsize(900, 620)
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        self.configure(fg_color="#0b1020")

        self.client = None
        self.config_error = ""
        self.conversation: list[dict[str, object]] = []
        self._request_active = False
        try:
            from google import genai

            self.client = genai.Client(api_key=load_config()["gemini_api_key"])
        except (MayaConfigError, ImportError) as exc:
            self.config_error = str(exc) if isinstance(exc, MayaConfigError) else (
                "Install requirements.txt to enable Gemini."
            )

        self.language = ctk.StringVar(value="English")
        self.speak_replies = ctk.BooleanVar(value=True)
        self._listen_stop = threading.Event()
        self._speech_paused = threading.Event()
        self._speech_lock = threading.Lock()
        self._listen_thread: threading.Thread | None = None
        self.status = ctk.StringVar(
            value="Ready" if self.client else "Gemini setup needed"
        )
        self._build_layout()
        self.protocol("WM_DELETE_WINDOW", self._close)

    def _build_layout(self) -> None:
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        sidebar = ctk.CTkScrollableFrame(
            self, width=260, corner_radius=0, fg_color="#10182b"
        )
        sidebar.grid(row=0, column=0, sticky="nsew")
        ctk.CTkLabel(
            sidebar, text="MAYA", font=ctk.CTkFont(size=28, weight="bold"),
            text_color="#9aaeff",
        ).pack(anchor="w", padx=24, pady=(28, 0))
        ctk.CTkLabel(
            sidebar, text="Your desktop companion", text_color="#91a0bb"
        ).pack(anchor="w", padx=24, pady=(0, 24))

        self._section(sidebar, "OPEN APPS")
        for app in APP_COMMANDS:
            self._button(sidebar, f"Open {app}", lambda value=app: self._run_action(
                lambda: launch_app(value), f"Opened {value.title()}"
            ))

        self._section(sidebar, "SYSTEM")
        controls = ctk.CTkFrame(sidebar, fg_color="transparent")
        controls.pack(fill="x", padx=18, pady=(2, 10))
        for label, action in (
            ("Volume −", lambda: self._adjust("volume", -10)),
            ("Volume +", lambda: self._adjust("volume", 10)),
            ("Mute / unmute", self._toggle_mute),
            ("Brightness −", lambda: self._adjust("brightness", -10)),
            ("Brightness +", lambda: self._adjust("brightness", 10)),
        ):
            ctk.CTkButton(
                controls, text=label, height=34, command=action,
                fg_color="#202b43", hover_color="#2b3a5a",
            ).pack(fill="x", pady=3)
        self._button(sidebar, "Lock computer", lambda: self._run_action(
            lock_computer, "Locking computer"
        ))

        self._section(sidebar, "FILES")
        self._button(sidebar, "Open a file…", self._choose_file)
        for folder in ("Downloads", "Documents", "Desktop"):
            self._button(
                sidebar,
                f"Open {folder}",
                lambda name=folder.casefold(): self._run_action(
                    lambda: open_folder(get_known_folder(name)),
                    f"Opened {folder}",
                ),
            )
        self._button(sidebar, "Delete a file…", self._delete_chosen_file,
                     color="#592c3b", hover="#75364b")
        self._button(sidebar, "Rename a file…", self._rename_chosen_file)
        self._button(sidebar, "Move a file…", self._move_chosen_file)
        self._button(sidebar, "Create a folder…", self._create_folder)

        self._section(sidebar, "WEB SEARCH")
        self.search_entry = ctk.CTkEntry(
            sidebar, placeholder_text="Search the web…", height=38
        )
        self.search_entry.pack(fill="x", padx=18, pady=(2, 6))
        self.search_entry.bind("<Return>", lambda _event: self._search())
        self._button(sidebar, "Search Google", self._search)

        main = ctk.CTkFrame(self, corner_radius=0, fg_color="#0b1020")
        main.grid(row=0, column=1, sticky="nsew", padx=26, pady=22)
        main.grid_columnconfigure(0, weight=1)
        main.grid_rowconfigure(1, weight=1)
        heading = ctk.CTkFrame(main, fg_color="transparent")
        heading.grid(row=0, column=0, sticky="ew", pady=(0, 16))
        ctk.CTkLabel(
            heading, text="Maya AI", font=ctk.CTkFont(size=26, weight="bold")
        ).pack(side="left")
        ctk.CTkLabel(
            heading, textvariable=self.status, text_color="#9aaeff"
        ).pack(side="right", padx=8)

        self.chat = ctk.CTkScrollableFrame(
            main, fg_color="#10182b", corner_radius=18
        )
        self.chat.grid(row=1, column=0, sticky="nsew")
        self._message(
            "Maya",
            "Namaste! I can chat in English or Hindi. Use the controls on the left "
            "or opt in to hands-free listening. Say commands to open supported "
            "apps/folders, adjust volume or brightness, search the web, and manage "
            "files. File deletion always asks for confirmation.",
        )
        if self.config_error:
            self._message("Setup", self.config_error)

        options = ctk.CTkFrame(main, fg_color="transparent")
        options.grid(row=2, column=0, sticky="ew", pady=(14, 8))
        ctk.CTkLabel(options, text="Voice language").pack(side="left", padx=(2, 8))
        self.language_menu = ctk.CTkOptionMenu(
            options, variable=self.language, values=list(VOICE_BY_LANGUAGE),
            width=130,
        )
        self.language_menu.pack(side="left")
        ctk.CTkCheckBox(
            options, text="Speak replies", variable=self.speak_replies,
            checkbox_width=18, checkbox_height=18,
        ).pack(side="right", padx=4)
        self.listen_button = ctk.CTkButton(
            options, text="Start hands-free listening", width=190,
            command=self._toggle_continuous_listening,
        )
        self.listen_button.pack(side="right", padx=8)

        composer = ctk.CTkFrame(main, fg_color="transparent")
        composer.grid(row=3, column=0, sticky="ew")
        composer.grid_columnconfigure(0, weight=1)
        self.prompt = ctk.CTkEntry(
            composer, placeholder_text="Ask Maya anything…", height=48,
            corner_radius=14,
        )
        self.prompt.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self.prompt.bind("<Return>", lambda _event: self._send())
        ctk.CTkButton(
            composer, text="🎙", width=48, height=48, command=self._listen,
            fg_color="#202b43", hover_color="#2b3a5a",
        ).grid(row=0, column=1, padx=(0, 8))
        self.send_button = ctk.CTkButton(
            composer, text="Send", width=86, height=48, command=self._send,
            corner_radius=14,
        )
        self.send_button.grid(row=0, column=2)
        ctk.CTkButton(
            main, text="Voice command examples", height=30,
            fg_color="transparent", hover_color="#17233b",
            command=self._show_voice_help,
        ).grid(row=4, column=0, sticky="e", pady=(6, 0))

    @staticmethod
    def _section(parent: ctk.CTkFrame, title: str) -> None:
        ctk.CTkLabel(
            parent, text=title, text_color="#6e7d9a",
            font=ctk.CTkFont(size=11, weight="bold"),
        ).pack(anchor="w", padx=20, pady=(14, 5))

    @staticmethod
    def _button(
        parent: ctk.CTkFrame, text: str, command, color: str = "#202b43",
        hover: str = "#2b3a5a",
    ) -> None:
        ctk.CTkButton(
            parent, text=text, command=command, height=35, anchor="w",
            fg_color=color, hover_color=hover,
        ).pack(fill="x", padx=18, pady=3)

    def _message(self, speaker: str, text: str) -> None:
        color = "#17233b" if speaker == "Maya" else "#20334c"
        bubble = ctk.CTkFrame(self.chat, fg_color=color, corner_radius=12)
        bubble.pack(fill="x", padx=10, pady=7)
        ctk.CTkLabel(
            bubble, text=speaker, text_color="#9aaeff",
            font=ctk.CTkFont(size=12, weight="bold"),
        ).pack(anchor="w", padx=13, pady=(9, 0))
        ctk.CTkLabel(
            bubble, text=text, justify="left", wraplength=680, anchor="w",
        ).pack(fill="x", padx=13, pady=(3, 10))
        self.chat.update_idletasks()
        self.chat._parent_canvas.yview_moveto(1.0)

    def _send(self) -> None:
        prompt = self.prompt.get().strip()
        if not prompt:
            return
        self.prompt.delete(0, "end")
        self._message("You", prompt)
        command = parse_local_command(prompt)
        if command is not None:
            self._execute_local_command(command)
            return
        if self.client is None:
            self._message("Maya", self.config_error or "Gemini is not configured.")
            return
        if self._request_active:
            self._message("Maya", "Please wait for my current reply.")
            return
        self._request_active = True
        self.conversation.append(
            {"role": "user", "parts": [{"text": prompt}]}
        )
        self.send_button.configure(state="disabled")
        self.status.set("Thinking…")
        threading.Thread(
            target=self._generate_reply,
            args=(self.conversation[-24:].copy(),),
            daemon=True,
        ).start()

    def _generate_reply(self, history: list[dict[str, object]]) -> None:
        try:
            contents: list[object] = list(history)
            for _ in range(5):
                response = self.client.models.generate_content(
                    model="gemini-2.5-flash",
                    contents=contents,
                    config={
                        "system_instruction": (
                            "You are Maya, a helpful Windows desktop assistant. "
                            "Reply naturally in the user's language. Use the "
                            "available functions whenever the user asks you to do "
                            "a supported PC action. Never claim an action happened "
                            "unless its function result confirms it. File pickers "
                            "and native confirmation dialogs are controlled by "
                            "the user. Never invent file paths or run shell "
                            "commands, scripts, or arbitrary programs."
                        ),
                        "tools": [
                            {"function_declarations": TOOL_DECLARATIONS}
                        ],
                    },
                )
                calls = response.function_calls or []
                if not calls:
                    text = response.text
                    if not text:
                        raise RuntimeError("Gemini returned an empty response.")
                    self._safe_after(self._reply_ready, text)
                    return
                if len(calls) > 5:
                    raise RuntimeError("Gemini requested too many actions at once.")
                candidates = response.candidates or []
                if not candidates or candidates[0].content is None:
                    raise RuntimeError("Gemini returned an invalid function request.")
                contents.append(candidates[0].content)
                tool_responses = []
                for call in calls:
                    result = self._invoke_ai_tool(call.name, dict(call.args or {}))
                    tool_responses.append(
                        {
                            "function_response": {
                                "name": call.name,
                                "response": result,
                            }
                        }
                    )
                contents.append({"role": "user", "parts": tool_responses})
            raise RuntimeError("Maya reached the maximum action limit for this turn.")
        except Exception as exc:
            self._safe_after(self._reply_failed, str(exc))

    def _invoke_ai_tool(self, name: str, arguments: dict[str, object]) -> dict[str, object]:
        completed = threading.Event()
        outcome: dict[str, object] = {}
        if not self._safe_after(
            self._dispatch_ai_tool, name, arguments, outcome, completed
        ):
            raise RuntimeError("Maya's window closed before the action could run.")
        if not completed.wait(timeout=300):
            raise TimeoutError("The PC action did not finish in time.")
        response = outcome.get("response")
        if not isinstance(response, dict):
            raise RuntimeError("Maya could not read the PC action result.")
        return response

    @staticmethod
    def _tool_string(arguments: dict[str, object], key: str) -> str:
        value = arguments.get(key)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"Gemini supplied an invalid {key}.")
        return value.strip()

    @staticmethod
    def _tool_level(arguments: dict[str, object]) -> int:
        value = arguments.get("level")
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 100:
            raise ValueError("Gemini supplied an invalid level from 0 to 100.")
        return value

    def _dispatch_ai_tool(
        self,
        name: str,
        arguments: dict[str, object],
        outcome: dict[str, object],
        completed: threading.Event,
    ) -> None:
        try:
            self.status.set(f"Working: {name.replace('_', ' ')}")
            message = self._perform_ai_tool(name, arguments)
            cancelled = message.startswith(
                ("The user cancelled", "The user declined")
            )
            outcome["response"] = {
                "ok": not cancelled,
                "message": message,
            }
            self._message("Maya", message)
        except (OSError, ValueError, TypeError, TclError) as exc:
            outcome["response"] = {"ok": False, "error": str(exc)}
            self._message("Maya", f"Could not complete that action: {exc}")
        finally:
            completed.set()

    def _perform_ai_tool(self, name: str, arguments: dict[str, object]) -> str:
        if name == "launch_app":
            app_name = self._tool_string(arguments, "app_name")
            if len(app_name) > 64:
                raise ValueError("App names must be 64 characters or fewer.")
            launch_app(app_name)
            return f"Opened {app_name}."
        if name == "search_web":
            query = self._tool_string(arguments, "query")
            if len(query) > 500:
                raise ValueError("Search queries must be 500 characters or fewer.")
            search_web(query)
            return f"Searched the web for {query}."
        if name == "set_volume":
            level = self._tool_level(arguments)
            set_volume(level)
            return f"Volume set to {level} percent."
        if name in {"adjust_volume", "adjust_brightness"}:
            direction = self._tool_string(arguments, "direction")
            if direction not in {"up", "down"}:
                raise ValueError("Direction must be up or down.")
            delta = 10 if direction == "up" else -10
            if name == "adjust_volume":
                adjust_volume(delta)
                return f"Volume adjusted {direction}."
            adjust_brightness(delta)
            return f"Brightness adjusted {direction}."
        if name == "mute_audio":
            muted = arguments.get("muted")
            if not isinstance(muted, bool):
                raise ValueError("Gemini supplied an invalid mute setting.")
            set_muted(muted)
            return "Audio muted." if muted else "Audio unmuted."
        if name == "set_brightness":
            level = self._tool_level(arguments)
            set_brightness(level)
            return f"Brightness set to {level} percent."
        if name == "open_folder":
            folder = self._tool_string(arguments, "folder").casefold()
            path = get_known_folder(folder)
            open_folder(path)
            return f"Opened {folder}."
        if name == "open_file":
            with self._pause_microphone_for_dialog():
                selected = filedialog.askopenfilename(
                    parent=self, title="Choose a file to open"
                )
                if not selected:
                    return "The user cancelled opening a file."
                open_file(Path(selected))
            return "Opened the file selected by the user."
        if name == "delete_file":
            with self._pause_microphone_for_dialog():
                selected = filedialog.askopenfilename(
                    parent=self, title="Choose one file to delete"
                )
                if not selected:
                    return "The user cancelled file deletion."
                path = Path(selected)
                if not messagebox.askyesno(
                    "Delete file?",
                    f"Permanently delete this file?\n\n{path}",
                    parent=self,
                ):
                    return "The user declined to delete the selected file."
                delete_file(path)
            return "Deleted the file selected and confirmed by the user."
        if name == "rename_file":
            with self._pause_microphone_for_dialog():
                selected = filedialog.askopenfilename(
                    parent=self, title="Choose a file to rename"
                )
                if not selected:
                    return "The user cancelled renaming a file."
                path = Path(selected)
                new_name = simpledialog.askstring(
                    "Rename file",
                    "New file name:",
                    initialvalue=path.name,
                    parent=self,
                )
                if not new_name:
                    return "The user cancelled renaming the file."
                rename_file(path, new_name)
            return "Renamed the file to the name selected by the user."
        if name == "move_file":
            with self._pause_microphone_for_dialog():
                selected = filedialog.askopenfilename(
                    parent=self, title="Choose a file to move"
                )
                if not selected:
                    return "The user cancelled moving a file."
                destination = filedialog.askdirectory(
                    parent=self, title="Choose the destination folder"
                )
                if not destination:
                    return "The user cancelled moving the file."
                move_file(Path(selected), Path(destination))
            return "Moved the file to the folder selected by the user."
        if name == "create_folder":
            with self._pause_microphone_for_dialog():
                parent = filedialog.askdirectory(
                    parent=self, title="Choose where to create a folder"
                )
                if not parent:
                    return "The user cancelled folder creation."
                folder_name = simpledialog.askstring(
                    "Create folder", "Folder name:", parent=self
                )
                if not folder_name:
                    return "The user cancelled folder creation."
                create_folder(Path(parent), folder_name)
            return "Created the folder with the name entered by the user."
        if name == "lock_computer":
            lock_computer()
            return "Locked the Windows computer."
        raise ValueError(f"Unknown Gemini action: {name}")

    def _reply_ready(self, text: str) -> None:
        self._request_active = False
        self.send_button.configure(state="normal")
        self.conversation.append({"role": "model", "parts": [{"text": text}]})
        self.conversation = self.conversation[-24:]
        self.status.set("Ready")
        self._say(text)

    def _say(self, text: str) -> None:
        self._message("Maya", text)
        if self.speak_replies.get():
            _locale, voice = VOICE_BY_LANGUAGE[self.language.get()]
            threading.Thread(
                target=self._speak, args=(text, voice), daemon=True
            ).start()

    def _reply_failed(self, error: str) -> None:
        self._request_active = False
        self.send_button.configure(state="normal")
        if self.conversation and self.conversation[-1]["role"] == "user":
            self.conversation.pop()
        self.status.set("Ready")
        self._message("Maya", f"Gemini request failed: {error}")

    def _speak(self, text: str, voice: str) -> None:
        async def synthesize() -> None:
            import edge_tts
            from playsound3 import playsound

            with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as audio:
                audio_path = Path(audio.name)
            try:
                await edge_tts.Communicate(text, voice).save(str(audio_path))
                playsound(str(audio_path))
            finally:
                audio_path.unlink(missing_ok=True)

        try:
            with self._speech_lock:
                self._speech_paused.set()
                try:
                    asyncio.run(synthesize())
                finally:
                    self._speech_paused.clear()
        except Exception as exc:
            self._safe_after(self.status.set, f"Speech failed: {exc}")

    def _listen(self) -> None:
        if self._listen_thread and self._listen_thread.is_alive():
            self._speech_failed("Hands-free listening is already active.")
            return
        if self._speech_paused.is_set():
            self.status.set("Wait until Maya finishes speaking.")
            return
        self.status.set("Listening…")
        locale, _voice = VOICE_BY_LANGUAGE[self.language.get()]
        threading.Thread(
            target=self._recognize_speech, args=(locale,), daemon=True
        ).start()

    def _recognize_speech(self, locale: str) -> None:
        try:
            import speech_recognition as sr

            recognizer = sr.Recognizer()
            with sr.Microphone() as source:
                recognizer.adjust_for_ambient_noise(source, duration=0.4)
                audio = recognizer.listen(source, timeout=6, phrase_time_limit=15)
            recognized = recognizer.recognize_google(audio, language=locale)
            self._safe_after(self._speech_ready, recognized)
        except Exception as exc:
            self._safe_after(self._speech_failed, str(exc))

    def _speech_ready(self, text: str) -> None:
        self.status.set("Ready")
        self.prompt.delete(0, "end")
        self.prompt.insert(0, text)
        self._send()

    def _speech_failed(self, error: str) -> None:
        self.status.set("Ready")
        self._message("Maya", f"Speech recognition failed: {error}")

    def _toggle_continuous_listening(self) -> None:
        if self._listen_thread and self._listen_thread.is_alive():
            self._listen_stop.set()
            self.listen_button.configure(text="Start hands-free listening")
            self.status.set("Stopping microphone…")
            return
        self._listen_stop.clear()
        locale, _voice = VOICE_BY_LANGUAGE[self.language.get()]
        self.language_menu.configure(state="disabled")
        self._listen_thread = threading.Thread(
            target=self._continuous_listen, args=(locale,), daemon=True
        )
        self._listen_thread.start()
        self.listen_button.configure(text="Stop hands-free listening")

    def _continuous_listen(self, locale: str) -> None:
        try:
            import speech_recognition as sr

            recognizer = sr.Recognizer()
            with sr.Microphone() as source:
                recognizer.adjust_for_ambient_noise(source, duration=0.5)
                self._safe_after(self.status.set, "Listening continuously…")
                while not self._listen_stop.is_set():
                    if self._speech_paused.wait(timeout=0.2):
                        continue
                    try:
                        audio = recognizer.listen(
                            source, timeout=1, phrase_time_limit=12
                        )
                    except sr.WaitTimeoutError:
                        continue
                    try:
                        phrase = recognizer.recognize_google(audio, language=locale)
                    except sr.UnknownValueError:
                        continue
                    except sr.RequestError as exc:
                        raise RuntimeError(f"Speech service unavailable: {exc}") from exc
                    self._safe_after(self._speech_ready, phrase)
        except Exception as exc:
            if not self._listen_stop.is_set():
                self._safe_after(self._speech_failed, str(exc))
        finally:
            self._safe_after(self._listening_stopped)

    def _listening_stopped(self) -> None:
        self.listen_button.configure(text="Start hands-free listening")
        self.language_menu.configure(state="normal")
        self.status.set("Ready")

    def _safe_after(self, callback, *args) -> bool:
        try:
            self.after(0, callback, *args)
            return True
        except (RuntimeError, TclError):
            return False

    def _close(self) -> None:
        self._listen_stop.set()
        self.destroy()

    @contextmanager
    def _pause_microphone_for_dialog(self):
        should_resume = bool(
            self._listen_thread
            and self._listen_thread.is_alive()
            and not self._listen_stop.is_set()
        )
        if should_resume:
            self._speech_paused.set()
        try:
            yield
        finally:
            if should_resume and not self._listen_stop.is_set():
                self._speech_paused.clear()

    def _run_action(self, action, success: str) -> bool:
        try:
            action()
            self.status.set(success)
            return True
        except (OSError, ValueError) as exc:
            messagebox.showerror("Maya AI", str(exc), parent=self)
            return False

    def _execute_local_command(self, command: LocalCommand) -> None:
        if command.action == "open_app":
            label = command.argument.title()
            if self._run_action(lambda: launch_app(command.argument), f"Opened {label}"):
                self._say(f"Opened {label}.")
        elif command.action in {"volume", "brightness"}:
            delta = int(command.argument)
            adjuster = adjust_volume if command.action == "volume" else adjust_brightness
            if self._run_action(
                lambda: adjuster(delta), f"{command.action.title()} adjusted"
            ):
                direction = "increased" if delta > 0 else "decreased"
                self._say(f"{command.action.title()} {direction}.")
        elif command.action == "web_search":
            if self._run_action(
                lambda: search_web(command.argument), "Search opened in your browser"
            ):
                self._say(f"Searching the web for: {command.argument}")
        elif command.action == "open_file":
            self._choose_file()
        elif command.action == "delete_file":
            self._delete_chosen_file()
        elif command.action == "open_folder":
            if self._run_action(
                lambda: open_folder(get_known_folder(command.argument)),
                f"Opened {command.argument}",
            ):
                self._say(f"Opened {command.argument}.")
        elif command.action == "mute":
            if self._run_action(lambda: set_muted(True), "Audio muted"):
                self._say("Audio muted.")
        elif command.action == "unmute":
            if self._run_action(lambda: set_muted(False), "Audio unmuted"):
                self._say("Audio unmuted.")
        elif command.action == "set_volume":
            level = int(command.argument)
            if self._run_action(lambda: set_volume(level), f"Volume set to {level}%"):
                self._say(f"Volume set to {level} percent.")
        elif command.action == "set_brightness":
            level = int(command.argument)
            if self._run_action(
                lambda: self._set_brightness(level), f"Brightness set to {level}%"
            ):
                self._say(f"Brightness set to {level} percent.")
        elif command.action == "lock":
            if self._run_action(lock_computer, "Locking computer"):
                self._say("Locking the computer.")
        elif command.action == "stop_listening":
            self._listen_stop.set()
            self.status.set("Voice listening stopped")
            self._say("Voice listening stopped.")
        elif command.action == "rename_file":
            self._rename_chosen_file()
        elif command.action == "move_file":
            self._move_chosen_file()
        elif command.action == "create_folder":
            self._create_folder()

    def _set_brightness(self, level: int) -> None:
        set_brightness(level)

    def _adjust(self, control: str, delta: int) -> None:
        adjuster = adjust_volume if control == "volume" else adjust_brightness
        self._run_action(
            lambda: adjuster(delta),
            f"{control.title()} adjusted",
        )

    def _toggle_mute(self) -> None:
        try:
            muted = toggle_mute()
            self.status.set("Audio muted" if muted else "Audio unmuted")
        except OSError as exc:
            messagebox.showerror("Maya AI", str(exc), parent=self)

    def _search(self) -> None:
        query = self.search_entry.get()
        self._run_action(lambda: search_web(query), "Search opened in your browser")

    def _choose_file(self) -> None:
        with self._pause_microphone_for_dialog():
            selected = filedialog.askopenfilename(parent=self, title="Choose a file")
            opened = bool(selected) and self._run_action(
                lambda: open_file(Path(selected)), "File opened"
            )
        if opened:
            self._say("File opened.")

    def _rename_chosen_file(self) -> None:
        with self._pause_microphone_for_dialog():
            selected = filedialog.askopenfilename(parent=self, title="Choose a file")
            if not selected:
                return
            path = Path(selected)
            name = simpledialog.askstring(
                "Rename file", "New file name:", initialvalue=path.name, parent=self
            )
            renamed = bool(name) and self._run_action(
                lambda: rename_file(path, name), "File renamed"
            )
        if renamed:
            self._say("File renamed.")

    def _move_chosen_file(self) -> None:
        with self._pause_microphone_for_dialog():
            selected = filedialog.askopenfilename(parent=self, title="Choose a file")
            if not selected:
                return
            destination = filedialog.askdirectory(
                parent=self, title="Choose destination folder"
            )
            moved = bool(destination) and self._run_action(
                lambda: move_file(Path(selected), Path(destination)), "File moved"
            )
        if moved:
            self._say("File moved.")

    def _create_folder(self) -> None:
        with self._pause_microphone_for_dialog():
            parent = filedialog.askdirectory(
                parent=self, title="Choose where to create the folder"
            )
            if not parent:
                return
            name = simpledialog.askstring("Create folder", "Folder name:", parent=self)
            created = bool(name) and self._run_action(
                lambda: create_folder(Path(parent), name), "Folder created"
            )
        if created:
            self._say("Folder created.")

    def _delete_chosen_file(self) -> None:
        with self._pause_microphone_for_dialog():
            selected = filedialog.askopenfilename(
                parent=self, title="Choose one file to delete"
            )
            if not selected:
                return
            path = Path(selected)
            confirmed = messagebox.askyesno(
                "Delete file?", f"Permanently delete this file?\n\n{path}",
                parent=self,
            )
            deleted = confirmed and self._run_action(
                lambda: delete_file(path), "File deleted"
            )
        if deleted:
            self._say("File deleted.")

    def _show_voice_help(self) -> None:
        messagebox.showinfo(
            "Maya voice commands",
            "English or Hindi; choose the voice language first.\n\n"
            "Open Notepad / नोटपैड खोलो\n"
            "Open Calculator / कैलकुलेटर खोलो\n"
            "Open Chrome / क्रोम खोलो\n"
            "Open browser / ब्राउज़र खोलो\n"
            "Open Settings / सेटिंग्स खोलो\n"
            "Open Downloads / डाउनलोड खोलो\n"
            "Search web for [words] / वेब पर खोजो [शब्द]\n"
            "Volume up, mute, set volume to 40 / आवाज़ 40 प्रतिशत\n"
            "Brightness down, set brightness to 60\n"
            "Open file, rename file, move file, delete file / फाइल हटाओ\n"
            "Create folder, lock computer, stop listening / सुनना बंद करो\n\n"
            "Hands-free listening is opt-in and can be stopped with its button. "
            "Speech recognition uses the online Google speech service.",
            parent=self,
        )


if __name__ == "__main__":
    MayaAI().mainloop()
