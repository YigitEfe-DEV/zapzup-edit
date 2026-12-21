#!/usr/bin/env python3
"""Generate a voiceover WAV from text with local TTS models.

Backends (install with scripts/setup_tts.sh):
  chatterbox  Chatterbox Multilingual: 23 languages incl. Turkish, best quality,
              voice cloning with --ref-audio. Slow on CPU.
  kokoro      Kokoro 82M (ONNX): fast, natural; en, es, fr, it, pt, hi, ja, zh. No Turkish.
  piper       Piper: very fast, Turkish and English voices included; good for drafts.

--backend auto: Turkish -> chatterbox (piper if chatterbox is missing); --ref-audio ->
chatterbox; everything else -> kokoro.

The script runs under the system python and re-executes itself with the TTS venv
python (${ZAPZUP_TTS_HOME:-~/.local/share/zapzup-edit}/venv) when needed.
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import List, Optional, Tuple

HOME = Path(os.environ.get("ZAPZUP_TTS_HOME", str(Path.home() / ".local/share/zapzup-edit")))
VENV_PY = HOME / "venv" / "bin" / "python"
MODELS = HOME / "models"
SETUP = Path(__file__).resolve().parent / "setup_tts.sh"

MODULES = {"kokoro": "kokoro_onnx", "piper": "piper", "chatterbox": "chatterbox"}
# Kokoro language codes (espeak) and a default voice per language.
KOKORO_LANGS = {
    "en": ("en-us", "af_heart"),
    "en-us": ("en-us", "af_heart"),
    "en-gb": ("en-gb", "bf_emma"),
    "es": ("es", "ef_dora"),
    "fr": ("fr-fr", "ff_siwis"),
    "it": ("it", "if_sara"),
    "pt": ("pt-br", "pf_dora"),
    "hi": ("hi", "hf_alpha"),
    "ja": ("ja", "jf_alpha"),
    "zh": ("cmn", "zf_xiaobei"),
}
PIPER_DEFAULTS = {"tr": "tr_TR-dfki-medium", "en": "en_US-lessac-medium"}
CHATTERBOX_LANGS = {
    "ar",
    "da",
    "de",
    "el",
    "en",
    "es",
    "fi",
    "fr",
    "he",
    "hi",
    "it",
    "ja",
    "ko",
    "ms",
    "nl",
    "no",
    "pl",
    "pt",
    "ru",
    "sv",
    "sw",
    "tr",
    "zh",
}
PAUSE_SECONDS = 0.25
MAX_CHUNK_CHARS = 220  # Chatterbox drifts on long inputs; keep chunks short.

EPILOG = """examples:
  voiceover.py edit/vo.wav --lang tr --text "Merhaba! Bugün size yeni bir şey göstereceğim."
  voiceover.py edit/vo.wav --lang tr --text-file script.txt --srt-out edit/vo.srt
  voiceover.py edit/vo.wav --lang en --voice am_michael --speed 1.05 --text "Welcome back."
  voiceover.py edit/vo.wav --lang tr --ref-audio my-voice.wav --text-file script.txt
  voiceover.py - --backend kokoro --list-voices
exit codes: 0 ok, 1 synthesis error, 2 usage error or backend not installed
"""


class UsageError(Exception):
    """A problem with the arguments or the environment that the user must fix."""


def build_parser() -> argparse.ArgumentParser:
    """Return the command-line parser."""
    p = argparse.ArgumentParser(
        description=__doc__, epilog=EPILOG, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("output", help="WAV file to write (48 kHz mono); '-' with --list-voices")
    src = p.add_mutually_exclusive_group()
    src.add_argument("--text", help="text to speak")
    src.add_argument("--text-file", help="UTF-8 text file to speak")
    p.add_argument("--backend", choices=["auto", *MODULES], default="auto")
    p.add_argument("--lang", default="en", help="language code: tr, en, en-gb, es, fr, ... (en)")
    p.add_argument("--voice", help="kokoro voice id or piper model name; see --list-voices")
    p.add_argument("--speed", type=float, default=1.0, help="speaking rate, 0.5-2.0 (1.0)")
    p.add_argument("--ref-audio", help="5-10 s clean clip of a voice to clone (chatterbox)")
    p.add_argument("--exaggeration", type=float, default=0.5, help="chatterbox emotion 0-1")
    p.add_argument("--cfg-weight", type=float, default=0.5, help="chatterbox pacing 0-1")
    p.add_argument("--seed", type=int, help="random seed for repeatable chatterbox takes")
    p.add_argument("--pause", type=float, default=PAUSE_SECONDS, help="pause between sentences")
    p.add_argument("--srt-out", help="also write an SRT with each sentence's real timing")
    p.add_argument("--list-voices", action="store_true", help="list voices and exit")
    return p


def pick_backend(requested: str, lang: str, ref_audio: Optional[str]) -> str:
    """Resolve 'auto' to a concrete backend and reject impossible combinations."""
    base = lang.split("-")[0]
    if ref_audio:
        if requested not in ("auto", "chatterbox"):
            raise UsageError("--ref-audio (voice cloning) only works with --backend chatterbox")
        return "chatterbox"
    if requested != "auto":
        return requested
    if base == "tr":
        return "chatterbox" if backend_available("chatterbox") else "piper"
    if lang in KOKORO_LANGS or base in KOKORO_LANGS:
        return "kokoro"
    if base in CHATTERBOX_LANGS:
        return "chatterbox"
    raise UsageError("no backend supports language '{}'".format(lang))


def backend_available(backend: str) -> bool:
    """Whether the backend's module imports here or in the TTS venv."""
    if importlib.util.find_spec(MODULES[backend]) is not None:
        return True
    if not VENV_PY.exists():
        return False
    probe = "import importlib.util,sys; sys.exit(importlib.util.find_spec('{}') is None)"
    return subprocess.run([str(VENV_PY), "-c", probe.format(MODULES[backend])]).returncode == 0


def ensure_runtime(backend: str) -> None:
    """Re-exec under the venv python if the backend is not importable here."""
    if importlib.util.find_spec(MODULES[backend]) is not None:
        return
    in_venv = Path(sys.executable).resolve() == VENV_PY.resolve() if VENV_PY.exists() else False
    if VENV_PY.exists() and not in_venv:
        os.execv(str(VENV_PY), [str(VENV_PY), str(Path(__file__).resolve()), *sys.argv[1:]])
    raise UsageError("{} is not installed. Run: bash {} {}".format(backend, SETUP, backend))


def split_sentences(text: str) -> List[str]:
    """Split text into sentences, breaking very long ones at commas or spaces."""
    text = re.sub(r"\s+", " ", text).strip()
    sentences = [s.strip() for s in re.split(r"(?<=[.!?…])\s+", text) if s.strip()]
    chunks: List[str] = []
    for sentence in sentences:
        while len(sentence) > MAX_CHUNK_CHARS:
            cut = sentence.rfind(", ", 0, MAX_CHUNK_CHARS)
            if cut < MAX_CHUNK_CHARS // 3:
                cut = sentence.rfind(" ", 0, MAX_CHUNK_CHARS)
            if cut <= 0:
                cut = MAX_CHUNK_CHARS
            chunks.append(sentence[: cut + 1].strip())
            sentence = sentence[cut + 1 :].strip()
        if sentence:
            chunks.append(sentence)
    return chunks


def kokoro_lang(lang: str) -> Tuple[str, str]:
    """Map a user language code to Kokoro's code and default voice."""
    key = lang.lower()
    if key in KOKORO_LANGS:
        return KOKORO_LANGS[key]
    if key.split("-")[0] in KOKORO_LANGS:
        return KOKORO_LANGS[key.split("-")[0]]
    if key.startswith("tr"):
        raise UsageError("Kokoro has no Turkish voice; use --backend chatterbox or piper")
    raise UsageError(
        "Kokoro does not support '{}'; supported: {}".format(lang, ", ".join(KOKORO_LANGS))
    )


class Synth:
    """Backend wrapper: load once, then synthesize chunks to float32 arrays."""

    def __init__(self, backend: str, args: argparse.Namespace) -> None:
        self.backend = backend
        self.args = args
        self.sample_rate = 24000
        if backend == "kokoro":
            from kokoro_onnx import Kokoro

            model = MODELS / "kokoro" / "kokoro-v1.0.onnx"
            voices = MODELS / "kokoro" / "voices-v1.0.bin"
            if not model.exists() or not voices.exists():
                raise UsageError("Kokoro model files missing. Run: bash {} kokoro".format(SETUP))
            self.engine = Kokoro(str(model), str(voices))
        elif backend == "piper":
            from piper import PiperVoice

            lang = args.lang.split("-")[0]
            name = args.voice or PIPER_DEFAULTS.get(lang)
            if not name:
                raise UsageError("no default Piper voice for '{}'; pass --voice".format(args.lang))
            path = Path(name) if name.endswith(".onnx") else MODELS / "piper" / (name + ".onnx")
            if not path.exists():
                raise UsageError("Piper voice not found: {} (see --list-voices)".format(path))
            self.engine = PiperVoice.load(str(path))
            self.sample_rate = self.engine.config.sample_rate
        else:
            import torch
            from chatterbox.mtl_tts import ChatterboxMultilingualTTS

            if args.lang.split("-")[0] not in CHATTERBOX_LANGS:
                raise UsageError("Chatterbox does not support '{}'".format(args.lang))
            if args.ref_audio and not Path(args.ref_audio).exists():
                raise UsageError("reference audio not found: " + args.ref_audio)
            if args.seed is not None:
                torch.manual_seed(args.seed)
            torch.set_num_threads(max(1, os.cpu_count() or 1))
            self.engine = ChatterboxMultilingualTTS.from_pretrained(device="cpu")
            self.sample_rate = self.engine.sr

    def __call__(self, text: str):  # -> numpy.ndarray
        """Synthesize one chunk."""
        import numpy as np

        if self.backend == "kokoro":
            lang, default_voice = kokoro_lang(self.args.lang)
            audio, sr = self.engine.create(
                text, voice=self.args.voice or default_voice, speed=self.args.speed, lang=lang
            )
            self.sample_rate = sr
            return np.asarray(audio, dtype=np.float32)
        if self.backend == "piper":
            from piper import SynthesisConfig

            config = SynthesisConfig(length_scale=1.0 / self.args.speed)
            parts = [
                chunk.audio_float_array for chunk in self.engine.synthesize(text, syn_config=config)
            ]
            return np.concatenate(parts).astype(np.float32) if parts else np.zeros(0, np.float32)
        wav = self.engine.generate(
            text,
            language_id=self.args.lang.split("-")[0],
            audio_prompt_path=self.args.ref_audio,
            exaggeration=self.args.exaggeration,
            cfg_weight=self.args.cfg_weight,
        )
        return wav.squeeze().cpu().numpy().astype(np.float32)


def list_voices(backend: str) -> None:
    """Print the voices available for a backend."""
    if backend == "kokoro":
        from kokoro_onnx import Kokoro

        engine = Kokoro(
            str(MODELS / "kokoro" / "kokoro-v1.0.onnx"), str(MODELS / "kokoro" / "voices-v1.0.bin")
        )
        voices = sorted(engine.get_voices())
        print("kokoro voices (prefix: a=US, b=UK, e=es, f=fr, i=it, p=pt, h=hi, j=ja, z=zh;")
        print("second letter f=female, m=male):")
        print("  " + " ".join(voices))
    elif backend == "piper":
        names = sorted(p.name[:-5] for p in (MODELS / "piper").glob("*.onnx"))
        print("piper voices installed in {}:".format(MODELS / "piper"))
        print("  " + (" ".join(names) or "(none)"))
        print("more: https://huggingface.co/rhasspy/piper-voices (put .onnx + .onnx.json there)")
    else:
        print("chatterbox: one built-in voice; clone any voice with --ref-audio clip.wav")
        print("languages: " + " ".join(sorted(CHATTERBOX_LANGS)))


def srt_time(seconds: float) -> str:
    """Format seconds as an SRT timestamp."""
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return "{:02d}:{:02d}:{:02d},{:03d}".format(h, m, s, ms)


def run(args: argparse.Namespace) -> int:
    """Synthesize every chunk, join with pauses, resample to 48 kHz, write SRT."""
    backend = pick_backend(args.backend, args.lang.lower(), args.ref_audio)
    if not args.list_voices:
        if args.text is None and args.text_file is None:
            raise UsageError("give --text or --text-file")
        if not 0.5 <= args.speed <= 2.0:
            raise UsageError("--speed must be between 0.5 and 2.0")
        if Path(args.output).suffix.lower() != ".wav":
            raise UsageError("output must be a .wav file")
        if backend == "kokoro":
            kokoro_lang(args.lang)  # rejects Turkish and unsupported languages early
        if args.text_file and not Path(args.text_file).is_file():
            raise UsageError("text file not found: " + args.text_file)
        text = args.text if args.text is not None else Path(args.text_file).read_text("utf-8")
        chunks = split_sentences(text)
        if not chunks:
            raise UsageError("text is empty")
    ensure_runtime(backend)
    if args.list_voices:
        list_voices(backend)
        return 0

    import numpy as np
    import soundfile as sf

    started = time.monotonic()
    synth = Synth(backend, args)
    pieces: List[np.ndarray] = []
    timings: List[Tuple[float, float, str]] = []
    cursor = 0.0
    for i, chunk in enumerate(chunks):
        audio = synth(chunk)
        seconds = len(audio) / synth.sample_rate
        timings.append((cursor, cursor + seconds, chunk))
        pieces.append(audio)
        cursor += seconds
        if i < len(chunks) - 1:
            pieces.append(np.zeros(int(synth.sample_rate * args.pause), dtype=np.float32))
            cursor += args.pause
        print("  [{}/{}] {:.2f}s  {}".format(i + 1, len(chunks), seconds, chunk[:60]))

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="voiceover-") as tmp:
        raw = Path(tmp) / "raw.wav"
        sf.write(str(raw), np.concatenate(pieces), synth.sample_rate)
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-i", str(raw), "-ar", "48000", "-ac", "1", str(out)],
            check=True,
        )
    if args.srt_out:
        rows = []
        for n, (start, end, chunk) in enumerate(timings, 1):
            rows += [str(n), "{} --> {}".format(srt_time(start), srt_time(end)), chunk, ""]
        Path(args.srt_out).write_text("\n".join(rows), encoding="utf-8")
    print(
        "wrote {} ({:.2f}s audio, {} in {:.1f}s)".format(
            out, cursor, backend, time.monotonic() - started
        )
    )
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    """Entry point."""
    args = build_parser().parse_args(argv)
    try:
        return run(args)
    except UsageError as exc:
        print("voiceover: " + str(exc), file=sys.stderr)
        return 2
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as exc:
        print("voiceover: synthesis failed: {}".format(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
