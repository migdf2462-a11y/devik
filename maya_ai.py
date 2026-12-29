"""Maya AI Windows desktop assistant."""

from __future__ import annotations

import asyncio
import threading
import tempfile
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from maya_core import (
    LocalCommand,
    MayaConfigError,
    adjust_brightness,
    adjust_volume,
    delete_file,
    launch_app,
    load_config,
    open_file,
    parse_local_command,
    search_web,
)


VOICE_BY_LANGUAGE = {
    "English": ("en-US", "en-US-JennyNeural"),
    "हिन्दी": ("hi-IN", "hi-IN-SwaraNeural"),
}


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
        try:
            from google import genai

            self.client = genai.Client(api_key=load_config()["gemini_api_key"])
        except (MayaConfigError, ImportError) as exc:
            self.config_error = str(exc) if isinstance(exc, MayaConfigError) else (
                "Install requirements.txt to enable Gemini."
            )

        self.language = ctk.StringVar(value="English")
        self.speak_replies = ctk.BooleanVar(value=True)
        self.status = ctk.StringVar(
            value="Ready" if self.client else "Gemini setup needed"
        )
        self._build_layout()

    def _build_layout(self) -> None:
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        sidebar = ctk.CTkFrame(self, width=260, corner_radius=0, fg_color="#10182b")
        sidebar.grid(row=0, column=0, sticky="nsew")
        sidebar.grid_propagate(False)
        ctk.CTkLabel(
            sidebar, text="MAYA", font=ctk.CTkFont(size=28, weight="bold"),
            text_color="#9aaeff",
        ).pack(anchor="w", padx=24, pady=(28, 0))
        ctk.CTkLabel(
            sidebar, text="Your desktop companion", text_color="#91a0bb"
        ).pack(anchor="w", padx=24, pady=(0, 24))

        self._section(sidebar, "OPEN APPS")
        for app in ("Notepad", "Calculator", "Paint", "File Explorer"):
            self._button(sidebar, f"Open {app}", lambda value=app: self._run_action(
                lambda: launch_app(value), f"Opened {app}"
            ))

        self._section(sidebar, "SYSTEM")
        controls = ctk.CTkFrame(sidebar, fg_color="transparent")
        controls.pack(fill="x", padx=18, pady=(2, 10))
        for label, action in (
            ("Volume −", lambda: self._adjust("volume", -10)),
            ("Volume +", lambda: self._adjust("volume", 10)),
            ("Brightness −", lambda: self._adjust("brightness", -10)),
            ("Brightness +", lambda: self._adjust("brightness", 10)),
        ):
            ctk.CTkButton(
                controls, text=label, height=34, command=action,
                fg_color="#202b43", hover_color="#2b3a5a",
            ).pack(fill="x", pady=3)

        self._section(sidebar, "FILES")
        self._button(sidebar, "Open a file…", self._choose_file)
        self._button(sidebar, "Delete a file…", self._delete_chosen_file,
                     color="#592c3b", hover="#75364b")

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
            "to open supported apps, adjust volume or brightness, search the web, "
            "and manage a selected file.",
        )
        if self.config_error:
            self._message("Setup", self.config_error)

        options = ctk.CTkFrame(main, fg_color="transparent")
        options.grid(row=2, column=0, sticky="ew", pady=(14, 8))
        ctk.CTkLabel(options, text="Voice language").pack(side="left", padx=(2, 8))
        ctk.CTkOptionMenu(
            options, variable=self.language, values=list(VOICE_BY_LANGUAGE),
            width=130,
        ).pack(side="left")
        ctk.CTkCheckBox(
            options, text="Speak replies", variable=self.speak_replies,
            checkbox_width=18, checkbox_height=18,
        ).pack(side="right", padx=4)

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
        ctk.CTkButton(
            composer, text="Send", width=86, height=48, command=self._send,
            corner_radius=14,
        ).grid(row=0, column=2)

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
        self.status.set("Thinking…")
        threading.Thread(target=self._generate_reply, args=(prompt,), daemon=True).start()

    def _generate_reply(self, prompt: str) -> None:
        try:
            response = self.client.models.generate_content(
                model="gemini-2.5-flash",
                contents=(
                    "You are Maya, a helpful desktop assistant. Reply naturally in "
                    "the user's language. Never claim to have performed a computer "
                    "action; Maya only performs actions through its visible, "
                    "user-operated controls.\n\n" + prompt
                ),
            )
            text = response.text
            if not text:
                raise RuntimeError("Gemini returned an empty response.")
            self.after(0, self._reply_ready, text)
        except Exception as exc:
            self.after(0, self._reply_failed, str(exc))

    def _reply_ready(self, text: str) -> None:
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
            asyncio.run(synthesize())
        except Exception as exc:
            self.after(0, self.status.set, f"Speech failed: {exc}")

    def _listen(self) -> None:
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
                audio = recognizer.listen(source, timeout=6, phrase_time_limit=15)
            recognized = recognizer.recognize_google(audio, language=locale)
            self.after(0, self._speech_ready, recognized)
        except Exception as exc:
            self.after(0, self._speech_failed, str(exc))

    def _speech_ready(self, text: str) -> None:
        self.status.set("Ready")
        self.prompt.delete(0, "end")
        self.prompt.insert(0, text)
        self._send()

    def _speech_failed(self, error: str) -> None:
        self.status.set("Ready")
        self._message("Maya", f"Speech recognition failed: {error}")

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

    def _adjust(self, control: str, delta: int) -> None:
        adjuster = adjust_volume if control == "volume" else adjust_brightness
        self._run_action(
            lambda: adjuster(delta),
            f"{control.title()} adjusted",
        )

    def _search(self) -> None:
        query = self.search_entry.get()
        self._run_action(lambda: search_web(query), "Search opened in your browser")

    def _choose_file(self) -> None:
        selected = filedialog.askopenfilename(parent=self, title="Choose a file")
        if selected:
            self._run_action(lambda: open_file(Path(selected)), "File opened")

    def _delete_chosen_file(self) -> None:
        selected = filedialog.askopenfilename(
            parent=self, title="Choose one file to delete"
        )
        if not selected:
            return
        path = Path(selected)
        if messagebox.askyesno(
            "Delete file?", f"Permanently delete this file?\n\n{path}",
            parent=self,
        ):
            self._run_action(lambda: delete_file(path), "File deleted")


if __name__ == "__main__":
    MayaAI().mainloop()
