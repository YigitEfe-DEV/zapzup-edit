# zapzup-edit

A Claude Code skill that edits any video from a plain-language request, in Turkish or English.
Send Claude a video and say what you want ("sessizlikleri at, dikey yap, altyazı ekle"); it
plans the edit, renders it with ffmpeg, checks the result frame by frame and hands back the file.

## Türkçe

### Ne yapar?

- Kesme, kırpma, aralık çıkarma, birleştirme, geçiş efektleri
- Sessizlik / boşluk temizleme (jump cut), dolgu kelime ve tekrar temizleme (transkript ile)
- Kelime kelime altyazı (TikTok, karaoke, sade, YouTube stilleri), Türkçe karakter desteği
- 9:16 / 1:1 / 4:5 / 16:9 yeniden çerçeveleme (kırpma, bulanık arka plan, dolgu)
- Zoom (punch-in), yazı ve logo ekleme, hız değiştirme
- Arka plan müziği + konuşma altında otomatik kısma (ducking), -14 LUFS ses normalizasyonu
- Yapay zeka seslendirme (TTS): Türkçe için Chatterbox Multilingual (ses klonlama dahil) ve Piper,
  İngilizce için Kokoro; hepsi yerel, CPU'da çalışır
- Renk düzeltme, stabilizasyon, GIF, kapak görseli, platforma göre dışa aktarma
- Animasyonlu intro / motion graphics için Remotion ve HTML yol haritası

Kaynak dosyaya asla dokunmaz; çıktılar videonun yanındaki `edit/` klasörüne yazılır.

### Kurulum

```bash
git clone https://github.com/YigitEfe-DEV/zapzup-edit ~/.claude/skills/zapzup-edit
# gerekli: ffmpeg + ffprobe (Fedora: sudo dnf install ffmpeg, Ubuntu: sudo apt install ffmpeg)
# isteğe bağlı, altyazı ve konuşmaya göre kesim için:
pip install faster-whisper
# isteğe bağlı, seslendirme için (ayrı bir venv'e kurar):
bash ~/.claude/skills/zapzup-edit/scripts/setup_tts.sh            # kokoro + piper (hafif)
bash ~/.claude/skills/zapzup-edit/scripts/setup_tts.sh chatterbox # en kaliteli Türkçe + klonlama (birkaç GB)
```

Sonra Claude Code'da bir video yolu verip isteğini yazman yeterli, ya da `/zapzup-edit` ile çağır.

## English

### What it does

Cut, trim, merge and transition; silence and filler removal; word-by-word captions; reframing
for TikTok / Reels / Shorts; zoom punch-ins, text and logo overlays, speed changes; music with
ducking and loudness normalization; local AI voiceover (Chatterbox Multilingual with voice
cloning, Kokoro, Piper); color, stabilization, GIFs, thumbnails, platform exports;
and a path to animated titles with Remotion or HTML when ffmpeg alone is not enough.

### Install

```bash
git clone https://github.com/YigitEfe-DEV/zapzup-edit ~/.claude/skills/zapzup-edit
# required: ffmpeg + ffprobe; optional for speech features:
pip install faster-whisper
# optional, text-to-speech backends in an isolated venv:
bash ~/.claude/skills/zapzup-edit/scripts/setup_tts.sh [kokoro|piper|chatterbox|all]
```

Works with any agent that loads `SKILL.md` skills (Claude Code, Codex `~/.codex/skills/`).

## Scripts (Python 3.9+, standard library only)

```bash
S=~/.claude/skills/zapzup-edit/scripts
python3 $S/probe.py talk.mp4 --human
python3 $S/transcribe.py talk.mp4 --language tr --out-dir edit/transcripts
python3 $S/silence_cut.py talk.mp4 edit/talk-tight.mp4 --threshold -35 --padding 0.12
python3 $S/captions_ass.py edit/transcripts/talk.words.json edit/talk.ass --video edit/talk-tight.mp4 --preset tiktok-bold
python3 $S/reframe.py edit/talk-tight.mp4 edit/talk-vertical.mp4 --aspect 9:16 --mode blur-pad
python3 $S/render_edl.py edit/edl.json edit/final.mp4
python3 $S/concat.py a.mp4 b.mp4 c.mp4 edit/merged.mp4 --xfade 0.5
python3 $S/extract_audio.py talk.mp4 edit/voice.mp3 --normalize
python3 $S/voiceover.py edit/vo.wav --lang tr --text-file script.txt --srt-out edit/vo.srt
python3 $S/snapshot.py edit/final.mp4 edit/verify/sheet.png --count 12
```

Every script has `--help` with examples. The EDL format is in
[references/edit-plan.md](references/edit-plan.md).

## Voiceover / Seslendirme

| Backend | Languages | Best for |
|---|---|---|
| [Chatterbox Multilingual](https://github.com/resemble-ai/chatterbox) | 23 incl. Turkish | highest quality, voice cloning (slow on CPU) |
| [Kokoro 82M](https://github.com/thewh1teagle/kokoro-onnx) | EN, ES, FR, IT, PT, HI, JA, ZH (no Turkish) | fast, natural English |
| [Piper](https://github.com/rhasspy/piper) | many incl. Turkish | very fast drafts |

`--backend auto` picks Chatterbox for Turkish (Piper if not installed), Kokoro for English.
Clone only your own voice or one you have consent to use. Details:
[references/voiceover.md](references/voiceover.md).

## Tests

```bash
bash tests/run_tests.sh
```

Builds synthetic media and checks every script with ffprobe.

## Credits

Original code and wording. The workflow ideas come from studying these public projects; no code
was copied from them. Thanks to their authors:

- [heygen-com/hyperframes](https://github.com/heygen-com/hyperframes): HTML-to-video compositions
- [kajisho5/ffmpeg-skill](https://github.com/kajisho5/ffmpeg-skill): ffmpeg recipe coverage
- [remotion-dev/skills](https://github.com/remotion-dev/skills): Remotion best practices
- [browser-use/video-use](https://github.com/browser-use/video-use): transcript-first editing, production hard rules
- [haidrrrry/claude-remotion-skill](https://github.com/haidrrrry/claude-remotion-skill): motion graphics with Remotion
- [social-media-skills/video-editing-skill](https://github.com/social-media-skills/video-editing-skill): social video workflow
- [Melvynx/video-agent-skills](https://github.com/Melvynx/video-agent-skills): shorts editing, captions, music beds
- [tenfoldmarc/video-edit-skill](https://github.com/tenfoldmarc/video-edit-skill): reels pipeline, safe-zone checks
- [iamaanahmad/agents-video-editing-skills](https://github.com/iamaanahmad/agents-video-editing-skills): broad tool catalog
- [Clipwing/skills](https://github.com/Clipwing/skills): clip and effects skills

## License

MIT
