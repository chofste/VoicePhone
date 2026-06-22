# HANDOFF — autonomous build briefing

This file is the briefing for the **Noctua autonomous night-shift** (headless
Claude Code) and for any contributor. It is self-contained: you do not need
external context to make progress.

## What this project is

A voice-controlled phone for **blind / visually impaired** users, on a Raspberry
Pi + FRITZ!Box. It announces who is calling and is operated entirely by voice
(plus one physical button). Built for a real blind grandmother in Germany. See
[README.md](README.md) for the full picture.

## Current status (done & tested)

- Full call **state machine** (`voicephone/app.py`): announce caller → listen →
  answer / decline / voicemail; outbound "call <name>"; button-while-ringing = answer.
- **FRITZ!Box call monitor** client (`callmonitor.py`), **baresip** SIP control
  over ctrl_tcp netstrings (`sip.py`), **Piper** TTS with espeak fallback
  (`tts.py`), **Vosk** STT + German intent parsing (`stt.py`), contacts with
  number normalisation (`contacts.py`), wake word + GPIO button (`wakeword.py`),
  configurable spoken language (`messages.py`, de/en).
- **14 tests pass** (`pytest`), all in mock mode — no hardware required.
- **One-command installer** (`install.sh`) and config/contacts examples.

## Hard rules — do NOT break these

1. **Keep `pytest` green.** Add tests for new logic. Everything must keep running
   **without hardware** (mock modes must stay intact).
2. **No cloud dependencies for call/speech handling.** Local-only is a core
   promise (privacy). Do not add a cloud STT/TTS as a default.
3. **Do not enable call recording of the other party** (German §201 StGB).
   Voicemail = the FRITZ!Box answering machine.
4. **German stays the default** spoken language (`language: de`). The grandmother
   depends on it. English must remain available, not replace it.
5. **Never commit secrets or real contacts.** `config.yaml` and `contacts.yaml`
   are git-ignored; keep it that way.
6. License is **MIT**; keep headers/notices consistent.

## Prioritised tasks (autonomous-friendly: no hardware needed)

Work top-down; each is independently shippable. Commit per task with a clear message.

1. **Per-language command keywords.** Move the German keyword sets in `stt.py`
   into a language-keyed structure (mirroring `messages.py`) and select by
   `config.language`. Add an English keyword set. Add tests for both languages.
2. ~~**GitHub Actions CI.** `.github/workflows/ci.yml` running `pytest` on
   Python 3.10–3.12. Add a status badge to the README.~~ ✅ **DONE** (badge in README).
3. **Remote contact editor (web).** A tiny Flask app (`voicephone/web.py`) bound
   to `127.0.0.1` (meant to sit behind the existing nginx + basic-auth) to
   view/add/edit/delete entries in `contacts.yaml`. Big-font, accessible HTML.
   Tests for the read/write/validate logic. Document it; make it opt-in.
4. **`voicephone doctor` command.** Validate config, check the Vosk model path,
   Piper binary/voice, baresip reachability, FRITZ!Box reachability, audio
   devices; print a clear pass/fail report. Wire as a CLI subcommand.
5. **Fuzzy/phonetic name matching.** Improve `contacts.number_for_name` for
   spoken-name variation (e.g. Kölner Phonetik / Soundex for German). Tests.
6. **Missed-call log + "who called".** Persist a small JSON log of recent calls;
   add a voice command to hear the last callers. Tests.
7. **Config validation & friendly errors.** Validate `config.yaml` on startup
   with actionable messages (e.g. missing model path) instead of stack traces.
8. **Repeat / unknown-caller handling polish.** Optional spoken "this number has
   called before / is in your contacts as X". Tests.
9. **Docs.** Add a button-wiring diagram (GPIO pin → button → GND), a
   troubleshooting section (no audio, baresip won't register, model paths), and a
   CONTRIBUTING.md.
10. **Optional FRITZ!Box TR-064 helpers** (read the phonebook to seed contacts;
    trigger an explicit voicemail redirect). Keep credentials in `.env`, opt-in.

## Out of scope for autonomous runs (needs the physical device)

Audio device tuning, the real GPIO button, baresip↔FRITZ!Box registration, live
call audio quality, wake-word sensitivity. Leave these for on-device testing;
note any code that will need such verification.

## How to verify your work

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest -q          # must stay green
python -m voicephone.app   # must still start in mock mode (Ctrl-D / 'q' to exit)
```

When in doubt, prefer a smaller, well-tested change over a large risky one.
