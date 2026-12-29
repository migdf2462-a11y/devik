# Maya AI

Maya AI is a Windows desktop assistant with a dark CustomTkinter interface,
Gemini chat with recent conversation context, English/Hindi speech input and
output, opt-in continuous listening, web search, Windows Start Menu app
launching, common Windows folders, volume and display brightness controls, and
file management.

## Setup

1. Install Python 3.11 on Windows.
2. Install dependencies with `python -m pip install -r requirements.txt`.
3. Copy `config.example.json` to `config.json` and set `gemini_api_key` to your
   Google AI Studio key. `config.json` is intentionally ignored by Git.
4. Run `python maya_ai.py`.

Microphone recognition uses SpeechRecognition's Google Web Speech recognizer and
requires an internet connection and a working microphone. Gemini chat and
Edge TTS also require internet access. Speech input supports Hindi and English;
the selected language controls both recognition and speech output. Continuous
microphone listening is opt-in and stops with the on-screen button.

You can ask Maya naturally to perform supported actions; Gemini function calling
chooses from the local action catalogue, and the app validates every argument
before using fixed OS helpers. For example, “open Chrome and search for today's
weather” can open the installed app and run a web search. Voice and typed
examples include `open notepad`, `open Chrome`, `open browser`, `open Settings`,
`open Downloads`, `set volume to 40`, `mute`,
`set brightness to 60`, `search web for ...`, `open file`, `rename file`,
`move file`, `create folder`, `delete file`, and `lock computer`. Hindi examples
include `नोटपैड खोलो`, `क्रोम खोलो`, `डाउनलोड खोलो`, `आवाज़ बढ़ाओ`, and
`वेब पर खोजो ...`. Installed applications can be opened by exact Windows Start
Menu shortcut name. Maya does not execute AI-generated commands or arbitrary
shell input. File actions use native pickers; deleting a file always requires
confirmation.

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
