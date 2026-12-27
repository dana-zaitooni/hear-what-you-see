import re
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Cue:
    start: float
    end: float
    text: str

    @property
    def duration(self):
        return self.end - self.start

    @property
    def chars_per_second(self):
        n = len(self.text.replace("\n", " "))
        return n / self.duration if self.duration > 0 else float("inf")


def split_time(seconds):
    total_ms = int(round(max(seconds, 0.0) * 1000))
    h, rem = divmod(total_ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return h, m, s, ms


def format_srt_time(seconds):
    h, m, s, ms = split_time(seconds)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def format_vtt_time(seconds):
    h, m, s, ms = split_time(seconds)
    return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"


TIME_PATTERN = re.compile(r"(\d+):(\d{2}):(\d{2})[,.](\d{3})")


def parse_time(stamp):
    match = TIME_PATTERN.fullmatch(stamp.strip())
    if not match:
        raise ValueError(f"Bad timestamp: {stamp}")
    h, m, s, ms = (int(x) for x in match.groups())
    return h * 3600 + m * 60 + s + ms / 1000


def to_srt(cues):
    blocks = []
    for i, cue in enumerate(cues, start=1):
        blocks.append(f"{i}\n{format_srt_time(cue.start)} --> {format_srt_time(cue.end)}\n"
                      f"{cue.text.strip()}\n")
    return "\n".join(blocks)


def to_vtt(cues):
    lines = ["WEBVTT", ""]
    for cue in cues:
        lines.append(f"{format_vtt_time(cue.start)} --> {format_vtt_time(cue.end)}")
        lines.append(cue.text.strip())
        lines.append("")
    return "\n".join(lines)


def to_plain_text(cues):
    return " ".join(c.text.replace("\n", " ").strip() for c in cues)


def save(cues, path):
    path = Path(path)
    if path.suffix.lower() == ".vtt":
        path.write_text(to_vtt(cues), encoding="utf-8")
    else:
        path.write_text(to_srt(cues), encoding="utf-8")
    return path


def parse_srt(content):
    cues = []
    content = content.replace("\r\n", "\n").lstrip("﻿")
    for block in re.split(r"\n\s*\n", content.strip()):
        lines = [ln for ln in block.split("\n") if ln.strip()]
        for i, line in enumerate(lines):
            if "-->" in line:
                start, end = (part.strip().split(" ")[0] for part in line.split("-->"))
                cues.append(Cue(parse_time(start), parse_time(end), "\n".join(lines[i + 1:])))
                break
    return cues


def load(path):
    text = Path(path).read_text(encoding="utf-8").lstrip("﻿")
    if text.startswith("WEBVTT"):
        text = text.split("\n", 1)[1] if "\n" in text else ""
    return parse_srt(text)
