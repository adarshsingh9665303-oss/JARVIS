# JARVIS — personal AI assistant for macOS (Apple Silicon)

**Status: Phase 1 (chat) + Phase 2 (voice) built.** Local chat with Ollama, dashboard, SQLite memory,
system monitor, permission + audit framework, and voice: "Hey JARVIS" wake word, offline speech
recognition (English + Hindi), spoken replies, interruptible speech, global mic mute.
Mac automation, planning and screen intelligence are **not built yet** (Phases 3–6) and JARVIS is
instructed never to claim otherwise.

**Python 3.12 is required for voice** (the speech libraries have no Python 3.15 build). `setup.sh` handles this.

## Install (copy-paste into the VS Code terminal)

1. Install Ollama from https://ollama.com/download and open it once.
2. In VS Code: File → Open Folder → choose this `JARVIS` folder. Open Terminal → New Terminal.
3. Run:
```bash
bash scripts/setup.sh
```
It checks your chip, installs Tkinter (via Homebrew) if missing, creates `.venv`, installs
packages, creates `.env`, downloads the model (`llama3.1:8b`, ~5 GB) and runs a health check.

4. Start JARVIS:
```bash
bash scripts/run.sh
```
Successful start: a dark window with a rotating blue orb, "OLLAMA: online" on the left,
CPU/RAM bars on the right.

## Voice: first-time check (do these in order)
```bash
bash scripts/run.sh --mic-test   # speak: the bar must move. If it stays 0, see 'Microphone permission'
bash scripts/run.sh --stt-test   # say a sentence: JARVIS prints it and says it back
bash scripts/run.sh              # full app
```
In the app: **TALK** = click, speak, pause (click again to finish early). **WAKE WORD: ON** = say "Hey JARVIS",
then your request. **MUTE MIC** fully closes the microphone. The MICROPHONE line always shows the real state.
Saying "Hey JARVIS" while it is talking interrupts it. Esc / STOP also silences it.

### Microphone permission (the #1 problem)
System Settings → Privacy & Security → Microphone → turn ON the app you start JARVIS from
(Terminal, iTerm, or Visual Studio Code). Quit that app fully (Cmd+Q), reopen, retry.
If it isn't listed: `tccutil reset Microphone`, then run `--mic-test` again.

## Using it
Type a message and press Enter. `Esc` or STOP interrupts a reply.
Commands: `/remember <text>`, `/facts`, `/forget`, `/clear`, `/help`.

## Useful commands
```bash
bash scripts/run.sh --check   # diagnostics (arch, Tkinter, Ollama, model)
bash scripts/run.sh --api     # local HTTP API on 127.0.0.1:8765 (/health /system /chat)
source .venv/bin/activate && python -m pytest -q   # run the tests
```

## Choosing a model (edit `.env`)
`JARVIS_MODEL=llama3.1:8b` (default, fast). With 32 GB RAM you can try `qwen2.5:14b`
(better Hindi/multilingual). After changing it run `ollama pull <name>`.

## Troubleshooting
| Symptom | Fix |
|---|---|
| `No module named tkinter` | `brew install python-tk` |
| OLLAMA: not running | Open the Ollama app, or run `ollama serve` |
| OLLAMA: model missing | `ollama pull llama3.1:8b` (or the model in `.env`) |
| `--check` says Architecture x86_64 | Your terminal runs under Rosetta; install native Homebrew/Python (`/opt/homebrew`) |
| Mic bar stays at 0 | macOS permission, see above |
| Wake word never triggers / triggers too often | Lower / raise `JARVIS_WAKE_THRESHOLD` in `.env` (0.3–0.8) |
| Hindi recognised badly | Set `JARVIS_STT_MODEL=medium` (slower, more accurate) and optionally `JARVIS_STT_LANG=hi` |
| Wrong microphone | `--mic-test` lists devices; put the number in `JARVIS_MIC_DEVICE` |
| Hindi voice not speaking | `say -v '?' \| grep hi_IN`; add the voice in System Settings → Accessibility → Spoken Content |
| First reply is slow | Model is loading into memory; later replies are fast (kept loaded 30 min) |

## Layout
```
app/main.py            entry point
app/core/              config, memory (SQLite), brain (Ollama), orchestrator (commands)
app/ui/                Tkinter dashboard, orb visualizer, widgets
app/voice/             textutils, speech (say), audio (mic), wakeword, listener (Whisper), service (state machine)
app/automation/system.py   CPU/RAM/disk/battery
app/security/permissions.py   allowed folders, approval gate (default: deny)
app/utils/logger.py    app log + audit log (logs/audit.jsonl)
app/api/server.py      local-only FastAPI
tests/                 28 automated tests
```
Empty folders (`agents/`, `database/`) are reserved for later phases.

## Security
No shell execution exists. File access is limited to `JARVIS_ALLOWED_DIRS`.
Delete/send/payment actions must go through `PermissionManager.approve()` which denies by default.
Secrets live in `.env` (git-ignored). All data stays on your Mac.

## Roadmap
3 Mac automation →
4 planning/memory/RAG → 5 screen intelligence → 6 packaging as a .app.
