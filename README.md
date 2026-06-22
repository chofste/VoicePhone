# VoicePhone 🟢📞

[![CI](https://github.com/chofste/VoicePhone/actions/workflows/ci.yml/badge.svg)](https://github.com/chofste/VoicePhone/actions/workflows/ci.yml)

**A voice-controlled phone for blind and visually impaired people**, built on a
Raspberry Pi and a **FRITZ!Box** router. Incoming calls are announced out loud
("Call from Anna"), and the user can **answer, decline, or send to voicemail by
voice** — no screen, no buttons to find. They can also place calls themselves:
*"Call Anna."*

> Built so my blind grandmother can use the phone on her own. Open source so
> anyone can build one for someone they love.

- **No Alexa / no cloud.** The FRITZ!Box does the telephony; everything else runs
  **locally** on the Pi. Call audio and speech recognition never leave the house
  (faster, and privacy-friendly).
- **Two ways to trigger hands-free:** a spoken wake word *and* a big physical
  button (whichever is easier in the moment).
- **Spoken language is configurable** (`de` / `en`, easy to add more).

---

## How it works

```
                ┌──────────────────────────────────────────────┐
   Landline ───►│  FRITZ!Box                                     │
                │   • Call monitor (port 1012) → who is calling  │
                │   • IP phone "oma-pi" (SIP)                     │
                └───────────────┬────────────────────────────────┘
                                │ LAN
                ┌───────────────▼────────────────────────────────┐
                │  Raspberry Pi  (this project)                   │
                │   call monitor → look up the name               │
                │   TTS (Piper)  → "Call from Anna"               │
                │   STT (Vosk)   → hears "answer" / "decline"     │
                │   SIP (baresip)→ answers / dials the call        │
                │   wake word + big button                         │
                └─────────────────────────────────────────────────┘
                         🔊🎙️ USB speakerphone
```

Two sources cooperate: the **call monitor** gives the caller's **number** the
instant the phone rings (→ look up the **name**), and **baresip** holds the
actual **call audio**.

---

## Quick install (one command on the Pi)

```bash
curl -fsSL https://raw.githubusercontent.com/chofste/voicephone/main/install.sh | bash
```

The installer asks for your FRITZ!Box IP, the SIP login, and the language, then
sets up everything (system packages, Python env, Vosk + Piper models, baresip,
config, and optional auto-start services). It is safe to re-run.

Then, **once**, enable the FRITZ!Box call monitor by dialing **`#96*5*`** on any
connected phone (disable again with `#96*4*`).

### Shopping list (~€120–180)

| Part | Recommendation | Why |
|---|---|---|
| Computer | Raspberry Pi 5 (or Pi 4, 4 GB) | runs offline TTS + speech recognition |
| Audio | USB speakerphone (Jabra Speak etc.) | good far-field mic + loud speaker in one |
| Button | large arcade button on a GPIO pin | findable by touch, no false triggers |
| Card | microSD 32 GB+ | operating system |
| Power | official Pi power supply | stable 24/7 |

---

## FRITZ!Box setup (5 minutes)

1. **Call monitor:** dial `#96*5*` on a connected phone (one time).
2. **IP phone:** *Telephony → Telephony Devices → Configure New Device → Telephone
   (with/without answering machine) → LAN/WLAN (IP telephone)*. Note the username
   and password — the installer asks for them.
3. Decide which numbers ring this device (so the Pi rings when the landline does).

---

## Voice commands

| Situation | The user says | Action |
|---|---|---|
| Phone is ringing | "answer" / "yes" *( "annehmen" / "ja" )* | accept the call |
| Phone is ringing | "decline" / "no" *( "ablehnen" / "nein" )* | reject the call |
| Phone is ringing | "voicemail" *( "Anrufbeantworter" )* | send to voicemail |
| Place a call | (button / wake word) "call Anna" *( "ruf Anna an" )* | dial Anna |
| During a call | "hang up" *( "auflegen" )* | end the call |
| Button while ringing | — | answer immediately |

> The default voice prompts and command keywords are **German** (set
> `language: de`). German speech recognition + commands are wired today; an
> English command set ships in `messages.py` and the Vosk EN model is supported —
> the keyword sets in `stt.py` are being generalised per language (see HANDOFF).

---

## Configuration

Everything is in `config.yaml` (copied from `config.example.yaml`). Contacts live
in `contacts.yaml`. Numbers may be in any common format — they are normalised
before matching. Neither file is committed (they hold private data).

```yaml
language: "de"          # voice language: de | en
fritzbox: { host: "192.168.178.1", callmonitor_port: 1012 }
wakeword: { enabled: true }
button:   { enabled: true, gpio_pin: 17 }
```

---

## Develop without hardware

Every module has a mock / dry-run mode, so you can run the whole app on a laptop:

```bash
pip install -e ".[dev]"
python -m voicephone.app      # dev console:
#   ENTER            → simulate the button (start an outbound call)
#   ring 0301234567  → simulate an incoming call
#   q                → quit
pytest                          # full test suite (no hardware needed)
```

---

## Privacy & legal

- **All speech processing is local** (Vosk + Piper). Nothing is sent to a cloud.
- **No call recording is built in.** In Germany, recording the other party
  without consent is a criminal offense (§201 StGB). "Voicemail" uses the
  FRITZ!Box's own answering machine, where the caller knows they are recorded.

---

## Project status

The application logic and call state machine are **complete and tested** (mock
mode; see `tests/`). What still needs validation **on real hardware** — audio
device selection, the GPIO button, baresip↔FRITZ!Box registration, live call
audio — is listed in [HANDOFF.md](HANDOFF.md), which is also the briefing for the
automated overnight build.

## License

MIT — see [LICENSE](LICENSE). Build one for someone who needs it.

🤖 Built with [Claude Code](https://claude.com/claude-code)
