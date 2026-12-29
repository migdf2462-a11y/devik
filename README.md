# Maya AI

Maya AI is a Windows desktop assistant with a dark CustomTkinter interface,
Gemini chat, English/Hindi speech input and output, web search, a small
allowlist of app launchers, volume and display brightness controls, and
file-picker-based open/delete actions.

## Setup

1. Install Python 3.11 on Windows.
2. Install dependencies with `python -m pip install -r requirements.txt`.
3. Copy `config.example.json` to `config.json` and set `gemini_api_key` to your
   Google AI Studio key. `config.json` is intentionally ignored by Git.
4. Run `python maya_ai.py`.

Microphone recognition uses SpeechRecognition's Google Web Speech recognizer and
requires an internet connection and a working microphone. Gemini chat and
Edge TTS also require internet access. Speech input supports Hindi and English;
the selected language controls both recognition and speech output.

Maya does not execute AI-generated commands or arbitrary shell input. System
actions are limited to the visible app allowlist and fixed-size volume/brightness
adjustments. Direct voice or text commands include `open notepad`,
`open calculator`, `volume up`, `brightness down`, and `search web for ...`;
equivalent basic Hindi commands are supported. Deleting a file requires
choosing that file and confirming the permanent deletion.

## Build the Windows executable

The `Build Maya AI for Windows` GitHub Actions workflow runs on every push and
can also be started manually. It packages `dist/MayaAI.exe` and uploads it as
the `MayaAI-windows` workflow artifact. The executable still needs a local
`config.json` beside it at runtime; do not put API keys into the build workflow
or commit them to the repository.

To build locally, install the requirements and run:

```powershell
pyinstaller --noconfirm --clean --onefile --windowed --name MayaAI --collect-all customtkinter --collect-all google.genai --collect-all edge_tts --collect-all playsound3 --collect-all speech_recognition --collect-all screen_brightness_control maya_ai.py
```
