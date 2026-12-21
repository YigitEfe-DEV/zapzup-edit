#!/usr/bin/env python3
"""Convert word-timed JSON or SRT captions into styled Advanced SubStation Alpha."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common  # noqa: E402


def ass_time(seconds: float) -> str:
    """Format seconds using ASS h:mm:ss.cc timestamps."""
    centiseconds = max(0, int(round(seconds * 100)))
    hours, remainder = divmod(centiseconds, 360000)
    minutes, remainder = divmod(remainder, 6000)
    whole_seconds, fraction = divmod(remainder, 100)
    return "{}:{:02d}:{:02d}.{:02d}".format(hours, minutes, whole_seconds, fraction)


def escape_text(text: str) -> str:
    """Escape ASS override delimiters in caption text."""
    return text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}").replace("\n", "\\N")


def parse_srt(path: str) -> List[Dict[str, Any]]:
    """Read SRT blocks and approximate word timing evenly across each block."""
    content = Path(path).read_text(encoding="utf-8-sig")
    blocks = re.split(r"\n\s*\n", content.strip())
    words: List[Dict[str, Any]] = []
    pattern = re.compile(r"(\d+):(\d{2}):(\d{2})[,\.](\d{3})")
    for block in blocks:
        lines = block.splitlines()
        timing = next((line for line in lines if "-->" in line), None)
        if timing is None:
            continue
        matches = pattern.findall(timing)
        if len(matches) != 2:
            continue
        times = [int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000 for h, m, s, ms in matches]
        text = " ".join(
            line for line in lines if "-->" not in line and not line.strip().isdigit()
        ).strip()
        tokens = text.split()
        if tokens:
            step = (times[1] - times[0]) / len(tokens)
            for index, token in enumerate(tokens):
                words.append(
                    {
                        "word": token,
                        "start": times[0] + index * step,
                        "end": times[0] + (index + 1) * step,
                        "prob": 1.0,
                    }
                )
    return words


def load_words(path: str) -> List[Dict[str, Any]]:
    """Load and validate a words JSON array or SRT file."""
    if Path(path).suffix.lower() == ".srt":
        return parse_srt(path)
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("words JSON must contain an array")
    result = []
    for item in data:
        text = str(item.get("word", "")).strip()
        if text:
            result.append({"word": text, "start": float(item["start"]), "end": float(item["end"])})
    return result


def group_words(
    words: List[Dict[str, Any]], max_words: int, max_chars: int
) -> List[List[Dict[str, Any]]]:
    """Group words until a size limit or a pause longer than 0.6 seconds."""
    groups: List[List[Dict[str, Any]]] = []
    current: List[Dict[str, Any]] = []
    char_count = 0
    for word in words:
        token = word["word"]
        next_count = char_count + len(token) + (1 if current else 0)
        if current and (
            len(current) >= max_words
            or next_count > max_chars
            or word["start"] - current[-1]["end"] > 0.6
        ):
            groups.append(current)
            current = []
            char_count = 0
        current.append(word)
        char_count += len(token) + (1 if len(current) > 1 else 0)
    if current:
        groups.append(current)
    return groups


def video_size(path: str) -> tuple[int, int]:
    """Read the first video stream dimensions with ffprobe."""
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height",
            "-of",
            "json",
            path,
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    stream = json.loads(result.stdout)["streams"][0]
    return int(stream["width"]), int(stream["height"])


def ass_color(value: str) -> str:
    """Convert #RRGGBB to ASS &HBBGGRR& notation, preserving ASS values."""
    value = value.strip()
    if value.startswith("&H"):
        return value
    if re.fullmatch(r"#[0-9A-Fa-f]{6}", value):
        red, green, blue = value[1:3], value[3:5], value[5:7]
        return "&H{}{}{}&".format(blue.upper(), green.upper(), red.upper())
    raise ValueError("Colors must be #RRGGBB or ASS &HAABBGGRR& values")


def line_text(group: List[Dict[str, Any]], uppercase: bool) -> List[str]:
    """Return the words with optional Turkish-aware uppercasing applied."""
    result = []
    for item in group:
        word = item["word"]
        if uppercase:
            word = word.replace("i", "İ").replace("ı", "I").upper()
        result.append(word)
    return result


def build_ass(
    words: List[Dict[str, Any]],
    width: int,
    height: int,
    preset: str,
    max_words: int,
    max_chars: int,
    uppercase: bool,
    font: str,
    size: Optional[int],
    position: str,
    highlight_color: str,
    primary_color: str,
    karaoke_mode: str,
) -> str:
    """Build complete ASS text for the requested caption style."""
    groups = group_words(words, max_words, max_chars)
    font_size = size or max(18, int(height * (0.055 if preset == "tiktok-bold" else 0.035)))
    primary = ass_color(primary_color)
    highlight = ass_color(highlight_color)
    outline = 4 if preset == "tiktok-bold" else 2
    border_style = 3 if preset == "youtube" else 1
    alignment = {"bottom": 2, "center": 5, "top": 8}[position]
    margin_v = int(height * 0.22) if height > width and position == "bottom" else int(height * 0.08)
    bold = -1 if preset == "tiktok-bold" else 0
    if preset == "minimal":
        outline, bold = 1, 0
    if preset == "youtube":
        outline = 8
    secondary = highlight if preset == "karaoke-highlight" else primary
    style_format = (
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding"
    )
    style_line = (
        "Style: Default,{font},{size},{primary},{secondary},&H00000000&,"
        "&H99000000&,{bold},0,0,0,100,100,0,0,{border_style},{outline},"
        "1,{alignment},60,60,{margin_v},1"
    ).format(
        font=font.replace(",", " "),
        size=font_size,
        primary=primary,
        secondary=secondary,
        bold=bold,
        border_style=border_style,
        outline=outline,
        alignment=alignment,
        margin_v=margin_v,
    )
    header = """[Script Info]
ScriptType: v4.00+
WrapStyle: 2
ScaledBorderAndShadow: yes
PlayResX: {width}
PlayResY: {height}

[V4+ Styles]
{style_format}
{style_line}

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""".format(width=width, height=height, style_format=style_format, style_line=style_line)
    events = []
    for group in groups:
        tokens = line_text(group, uppercase)
        start, end = group[0]["start"], group[-1]["end"]
        if preset == "karaoke-highlight" and karaoke_mode == "k":
            parts = []
            for word, item in zip(tokens, group):
                duration = max(1, int(round((item["end"] - item["start"]) * 100)))
                parts.append("{\\k" + str(duration) + "}" + escape_text(word))
            text = " ".join(parts)
            events.append(
                "Dialogue: 0,{},{},Default,,0,0,0,,{}".format(ass_time(start), ass_time(end), text)
            )
        elif preset == "karaoke-highlight":
            for index, item in enumerate(group):
                event_start = group[0]["start"] if index == 0 else item["start"]
                event_end = group[index + 1]["start"] if index + 1 < len(group) else end
                highlighted = []
                for word_index, token in enumerate(tokens):
                    if word_index == index:
                        highlighted.append(
                            "{\\c" + highlight + "}" + escape_text(token) + "{\\c" + primary + "}"
                        )
                    else:
                        highlighted.append(escape_text(token))
                events.append(
                    "Dialogue: 0,{},{},Default,,0,0,0,,{}".format(
                        ass_time(event_start), ass_time(event_end), " ".join(highlighted)
                    )
                )
        else:
            events.append(
                "Dialogue: 0,{},{},Default,,0,0,0,,{}".format(
                    ass_time(start), ass_time(end), " ".join(escape_text(token) for token in tokens)
                )
            )
    return header + "\n".join(events) + ("\n" if events else "")


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line parser."""
    parser = argparse.ArgumentParser(
        description="Create a styled ASS subtitle file from word timings or SRT.",
        epilog="Examples: captions_ass.py clip.words.json clip.ass --video clip.mp4; "
        "captions_ass.py captions.srt out.ass --preset minimal --width 1080 --height 1920",
    )
    parser.add_argument("input", help="words JSON or SRT file")
    parser.add_argument("output", help="output ASS file")
    parser.add_argument("--video", help="video used to read PlayRes dimensions")
    parser.add_argument("--width", type=int, help="PlayRes width (use with --height)")
    parser.add_argument("--height", type=int, help="PlayRes height (use with --width)")
    parser.add_argument(
        "--preset",
        choices=("tiktok-bold", "karaoke-highlight", "minimal", "youtube"),
        default="tiktok-bold",
    )
    parser.add_argument("--max-words", type=int, default=4)
    parser.add_argument("--max-chars", type=int, default=36)
    parser.add_argument("--uppercase", action="store_true")
    parser.add_argument("--font", default="Arial")
    parser.add_argument("--size", type=int)
    parser.add_argument("--position", choices=("bottom", "center", "top"), default="bottom")
    parser.add_argument("--highlight-color", default="#FFD400")
    parser.add_argument("--primary-color", default="#FFFFFF")
    parser.add_argument("--karaoke-mode", choices=("events", "k"), default="events")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Read input timings and write an ASS subtitle file."""
    args = build_parser().parse_args(argv)
    try:
        if args.max_words < 1 or args.max_chars < 1:
            raise ValueError("--max-words and --max-chars must be positive")
        if args.video:
            width, height = video_size(args.video)
            if args.width and args.width != width or args.height and args.height != height:
                raise ValueError("--width/--height conflict with dimensions read from --video")
        elif args.width and args.height:
            width, height = args.width, args.height
        else:
            raise ValueError("provide --video or both --width and --height")
        if width < 1 or height < 1:
            raise ValueError("dimensions must be positive")
        _common.safe_output(args.input, args.output)
        words = load_words(args.input)
        content = build_ass(
            words,
            width,
            height,
            args.preset,
            args.max_words,
            args.max_chars,
            args.uppercase,
            args.font,
            args.size,
            args.position,
            args.highlight_color,
            args.primary_color,
            args.karaoke_mode,
        )
        Path(args.output).write_text(content, encoding="utf-8")
        return 0
    except (
        OSError,
        ValueError,
        KeyError,
        json.JSONDecodeError,
        subprocess.CalledProcessError,
    ) as exc:
        print("captions_ass.py: {}".format(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
