# Voiceover (text to speech)

Read this when the user wants narration, a dubbed line, an AI voice reading a script, or a
voice clone ("seslendirme ekle", "bu metni oku", "yapay zeka sesi", "sesimi klonla").

## Backends

All run locally on CPU from an isolated venv (`scripts/setup_tts.sh`). Nothing leaves the
machine.

| Backend | Languages | Quality | Speed on CPU | Voice cloning | License |
|---|---|---|---|---|---|
| **Chatterbox Multilingual** (Resemble AI, 0.5B) | 23 incl. **Turkish**, English, German, French, Spanish, Arabic, ... | best here; natural prosody, emotion control | slow (several x real time) | yes, from a 5-10 s clean clip | MIT (check upstream) |
| **Kokoro 82M** (kokoro-onnx) | English (US/UK), Spanish, French, Italian, Portuguese, Hindi, Japanese, Chinese. **No Turkish** | very good for its size | fast (faster than real time) | no, preset voices | Apache-2.0 |
| **Piper** (rhasspy) | many incl. **Turkish** (`tr_TR` voices) | good, a bit robotic | very fast | no | MIT, voice licenses vary |

Default choice (what `--backend auto` does):

- Turkish: **Chatterbox** if installed (quality), else **Piper** (speed, drafts).
- English and other Kokoro languages: **Kokoro**. Use Chatterbox when the user wants a
  more expressive read or a cloned voice.
- `--ref-audio` given: **Chatterbox** (the only one that clones).

Cloud option: the ElevenLabs connector (if authorized in claude.ai connector settings) gives
studio-grade voices and cloning, but sends text to a paid service and spends credits. Use it
only when the user asks for it.

## Setup (once)

```bash
bash "$SK/scripts/setup_tts.sh"              # kokoro + piper (light, ~0.5 GB)
bash "$SK/scripts/setup_tts.sh" chatterbox   # adds CPU torch + Chatterbox (several GB)
```

Nothing is installed in advance. The first time a voiceover is needed, `voiceover.py` exits
with code 2 and prints the setup command: tell the user what it downloads (kokoro ~0.35 GB,
piper ~0.1 GB, chatterbox several GB) and run it only after they agree.
Everything goes to `${ZAPZUP_TTS_HOME:-~/.local/share/zapzup-edit}`. `voiceover.py` finds
the venv by itself; exit code 2 means the backend is not installed and prints the command.

## Making a voiceover

```bash
# Turkish, best quality
python3 "$SK/scripts/voiceover.py" edit/vo.wav --lang tr --text-file edit/script.txt --srt-out edit/vo.srt
# English, fast
python3 "$SK/scripts/voiceover.py" edit/vo.wav --lang en --voice af_heart --text "Welcome back."
# Cloned voice (needs the speaker's consent)
python3 "$SK/scripts/voiceover.py" edit/vo.wav --lang tr --ref-audio edit/my-voice.wav --text-file edit/script.txt
# See available voices
python3 "$SK/scripts/voiceover.py" x.wav --backend kokoro --list-voices
```

Tuning:

- `--speed 0.9-1.15`: pace. Shorts usually want 1.05-1.1.
- Chatterbox `--exaggeration` (0.25 calm, 0.5 neutral, 0.7+ energetic) and `--cfg-weight`
  (lower, e.g. 0.3, for slower and more deliberate delivery; 0 reduces accent carry-over when
  the reference clip is in another language).
- `--seed` for repeatable takes; try 2-3 seeds and pick the best by listening for
  mispronunciations.

## Writing the script for TTS

- Short sentences (under ~25 words). Long sentences drift and lose energy.
- Write numbers, dates and abbreviations as words ("2026" to "iki bin yirmi altı",
  "vs." to "ve saire") when pronunciation matters.
- Punctuation drives pauses: comma short, period long. Use "..." for a deliberate pause.
- Brand names: spell phonetically if a test read gets them wrong.

## Putting it in the edit

Add it to the EDL (`references/edit-plan.md`, `voiceovers`):

```json
"voiceovers": [{"path": "edit/vo.wav", "start": 0.5, "volume": 1.0, "fade_in": 0.05, "fade_out": 0.2}],
"music": {"path": "music.mp3", "volume": 0.2, "duck": true}
```

Music ducks under the voiceover automatically. Plan the cut around the voiceover length: get
its duration first (`probe.py edit/vo.wav`), then make the picture segments cover it.

Captions for a voiceover: `--srt-out` gives sentence-level timings. Shift them by the
voiceover `start` and convert with `captions_ass.py`; for word-by-word captions, transcribe
the voiceover WAV with `transcribe.py` instead.

To replace the original audio entirely, set `"audio": {"program_volume": 0}` in the EDL; use
0.2-0.4 to keep it quietly under the narration.

## Rules

- **Voice cloning only with consent.** Clone the user's own voice or a voice they confirm
  they have the right to use. Refuse to clone a public figure or another real person for
  content that pretends to be them.
- Tell the user it is a synthetic voice when they publish, if the platform requires labeling
  AI audio (TikTok, YouTube and Instagram do for realistic synthetic content).
- Listen-check: transcribe the result (`transcribe.py`) and compare with the script to catch
  skipped or garbled words before delivering.
