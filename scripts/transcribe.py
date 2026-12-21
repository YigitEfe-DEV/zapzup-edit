#!/usr/bin/env python3
"""Transcribe media to word-timed JSON, segment JSON, SRT, and plain text."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common  # noqa: E402


def format_srt_time(seconds: float) -> str:
    """Format seconds as an SRT timestamp."""
    milliseconds = max(0, int(round(seconds * 1000)))
    hours, remainder = divmod(milliseconds, 3600000)
    minutes, remainder = divmod(remainder, 60000)
    whole_seconds, millis = divmod(remainder, 1000)
    return "{:02d}:{:02d}:{:02d},{:03d}".format(hours, minutes, whole_seconds, millis)


def write_outputs(
    words: List[Dict[str, Any]],
    segments: List[Dict[str, Any]],
    out_dir: Path,
    stem: str,
    source: Optional[str] = None,
) -> None:
    """Write the four transcript formats to the output directory."""
    targets = [
        out_dir / (stem + suffix) for suffix in (".words.json", ".segments.json", ".srt", ".txt")
    ]
    if source and any(target.resolve() == Path(source).resolve() for target in targets):
        raise ValueError("Transcript outputs must not overwrite the input file")
    out_dir.mkdir(parents=True, exist_ok=True)
    words_text = json.dumps(words, ensure_ascii=False, indent=2) + "\n"
    segments_text = json.dumps(segments, ensure_ascii=False, indent=2) + "\n"
    (out_dir / (stem + ".words.json")).write_text(words_text, encoding="utf-8")
    (out_dir / (stem + ".segments.json")).write_text(segments_text, encoding="utf-8")
    srt = []
    for index, segment in enumerate(segments, 1):
        srt.append(
            "{}\n{} --> {}\n{}".format(
                index,
                format_srt_time(segment["start"]),
                format_srt_time(segment["end"]),
                segment["text"].strip(),
            )
        )
    srt_text = "\n\n".join(srt) + ("\n" if srt else "")
    plain_text = " ".join(item["text"].strip() for item in segments).strip() + "\n"
    (out_dir / (stem + ".srt")).write_text(srt_text, encoding="utf-8")
    (out_dir / (stem + ".txt")).write_text(plain_text, encoding="utf-8")


def load_words(path: str) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Load a words JSON array and group word records into transcript segments."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("words JSON must contain an array")
    words = []
    for item in data:
        word = str(item.get("word", "")).strip()
        if not word:
            continue
        words.append(
            {
                "word": word,
                "start": float(item["start"]),
                "end": float(item["end"]),
                "prob": float(item.get("prob", item.get("probability", 0.0))),
            }
        )
    segments: List[Dict[str, Any]] = []
    for word in words:
        if not segments or word["start"] - segments[-1]["end"] > 1.0:
            segments.append({"start": word["start"], "end": word["end"], "text": word["word"]})
        else:
            segments[-1]["end"] = word["end"]
            segments[-1]["text"] += " " + word["word"]
    return words, segments


def transcribe_faster(
    wav: str, model_name: str, language: Optional[str], device: str
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Transcribe with faster-whisper and return words plus segments."""
    from faster_whisper import WhisperModel  # type: ignore

    model = WhisperModel(model_name, device=device)
    detected_language = None if language == "auto" else language
    result, _info = model.transcribe(
        wav, language=detected_language, word_timestamps=True, vad_filter=True
    )
    words: List[Dict[str, Any]] = []
    segments: List[Dict[str, Any]] = []
    for segment in result:
        segments.append(
            {"start": float(segment.start), "end": float(segment.end), "text": segment.text}
        )
        for item in segment.words or []:
            words.append(
                {
                    "word": item.word.strip(),
                    "start": float(item.start),
                    "end": float(item.end),
                    "prob": float(item.probability or 0.0),
                }
            )
    return words, segments


def transcribe_openai(
    wav: str, model_name: str, language: Optional[str]
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Transcribe with openai-whisper and return words plus segments."""
    import whisper  # type: ignore

    model = whisper.load_model(model_name)
    options: Dict[str, Any] = {"word_timestamps": True}
    if language and language != "auto":
        options["language"] = language
    result = model.transcribe(wav, **options)
    words: List[Dict[str, Any]] = []
    segments = []
    for segment in result.get("segments", []):
        segments.append(
            {
                "start": float(segment["start"]),
                "end": float(segment["end"]),
                "text": segment["text"],
            }
        )
        for item in segment.get("words", []):
            words.append(
                {
                    "word": str(item["word"]).strip(),
                    "start": float(item["start"]),
                    "end": float(item["end"]),
                    "prob": float(item.get("probability", 0.0)),
                }
            )
    return words, segments


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line parser."""
    parser = argparse.ArgumentParser(
        description="Transcribe audio or regenerate transcript files from words JSON.",
        epilog="Examples: transcribe.py clip.mp4 --language tr; "
        "transcribe.py --from-words clip.words.json --out-dir captions",
    )
    parser.add_argument("input", nargs="?", help="media file; optional with --from-words")
    parser.add_argument("--model", default="small", help="Whisper model name (default: small)")
    parser.add_argument(
        "--language", default="auto", help="auto or a language code such as tr or en"
    )
    parser.add_argument("--device", default="auto", help="faster-whisper device (default: auto)")
    parser.add_argument("--out-dir", default=".", help="directory for transcript outputs")
    parser.add_argument(
        "--from-words", metavar="JSON", help="regenerate SRT/TXT/JSON from words JSON"
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Run transcription or regenerate transcript files."""
    args = build_parser().parse_args(argv)
    try:
        output_dir = Path(args.out_dir)
        if args.from_words:
            words, segments = load_words(args.from_words)
            write_outputs(
                words,
                segments,
                output_dir,
                Path(args.from_words).name.removesuffix(".words.json"),
                args.from_words,
            )
            return 0
        if not args.input:
            raise ValueError("input media is required unless --from-words is used")
        _common.require_tools()
        if not _common.has_audio(args.input):
            raise ValueError("Input has no audio stream")
        language = None if args.language == "auto" else args.language
        with tempfile.TemporaryDirectory(prefix="zapzup-transcribe-") as temp_dir:
            wav = str(Path(temp_dir) / "audio.wav")
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-v",
                    "error",
                    "-i",
                    args.input,
                    "-vn",
                    "-ac",
                    "1",
                    "-ar",
                    "16000",
                    "-c:a",
                    "pcm_s16le",
                    wav,
                ],
                check=True,
            )
            try:
                words, segments = transcribe_faster(wav, args.model, language, args.device)
            except ImportError:
                try:
                    words, segments = transcribe_openai(wav, args.model, language)
                except ImportError:
                    print(
                        "transcribe.py: Whisper is not installed; install it with "
                        "pip install faster-whisper",
                        file=sys.stderr,
                    )
                    return 2
        write_outputs(words, segments, output_dir, Path(args.input).stem, args.input)
        return 0
    except (
        OSError,
        ValueError,
        KeyError,
        json.JSONDecodeError,
        subprocess.CalledProcessError,
        RuntimeError,
    ) as exc:
        print("transcribe.py: {}".format(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
