from dataclasses import dataclass

from .subtitles import Cue

SENTENCE_END = (".", "?", "!")
CLAUSE_END = (",", ";", ":")
ABBREVIATIONS = ("dr.", "mr.", "mrs.", "ms.", "prof.")


@dataclass
class Word:
    text: str
    start: float
    end: float


@dataclass
class SegmentRules:
    max_chars: int = 42
    max_lines: int = 2
    max_duration: float = 6.0
    min_duration: float = 1.0
    pause_split: float = 0.7
    min_gap: float = 0.05


def join_words(words):
    return " ".join(w.text.strip() for w in words if w.text.strip())


def ends_sentence(word):
    text = word.strip()
    return text.endswith(SENTENCE_END) and text.lower() not in ABBREVIATIONS


def build_cues(words, rules=None):
    rules = rules or SegmentRules()
    limit = rules.max_chars * rules.max_lines
    groups = []
    current = []

    for word in words:
        if not word.text.strip():
            continue
        if current:
            lines = wrap_lines(join_words(current + [word]), rules.max_chars, rules.max_lines)
            too_long = len(lines) > rules.max_lines or any(len(ln) > rules.max_chars for ln in lines)
            too_slow = word.end - current[0].start > rules.max_duration
            paused = word.start - current[-1].end > rules.pause_split
            if too_long or too_slow or paused:
                groups.append(current)
                current = []
        current.append(word)

        length = len(join_words(current))
        if ends_sentence(word.text) and length >= 12:
            groups.append(current)
            current = []
        elif word.text.strip().endswith(CLAUSE_END) and length >= limit * 0.75:
            groups.append(current)
            current = []

    if current:
        groups.append(current)

    cues = []
    for g in groups:
        text = "\n".join(wrap_lines(join_words(g), rules.max_chars, rules.max_lines))
        cues.append(Cue(g[0].start, g[-1].end, text))
    return fix_timing(cues, rules)


def fix_timing(cues, rules=None):
    rules = rules or SegmentRules()
    for i, cue in enumerate(cues):
        next_start = cues[i + 1].start if i + 1 < len(cues) else None
        if cue.duration < rules.min_duration:
            new_end = cue.start + rules.min_duration
            if next_start is not None:
                new_end = min(new_end, next_start - rules.min_gap)
            cue.end = max(cue.end, new_end)
        if next_start is not None and cue.end > next_start - rules.min_gap:
            cue.end = max(cue.start + 0.01, next_start - rules.min_gap)
    return cues


def wrap_lines(text, max_chars=42, max_lines=2):
    text = " ".join(text.split())
    if len(text) <= max_chars or max_lines < 2:
        return [text]

    words = text.split(" ")
    best_score, best_split = None, None
    for i in range(1, len(words)):
        first, second = " ".join(words[:i]), " ".join(words[i:])
        if len(first) > max_chars or len(second) > max_chars:
            continue
        score = abs(len(first) - len(second))
        if first.endswith(CLAUSE_END + SENTENCE_END):
            score -= 8
        if best_score is None or score < best_score:
            best_score, best_split = score, i

    if best_split is not None:
        return [" ".join(words[:best_split]), " ".join(words[best_split:])]

    lines, line = [], ""
    for w in words:
        if line and len(line) + 1 + len(w) > max_chars:
            lines.append(line)
            line = w
        else:
            line = f"{line} {w}".strip()
    lines.append(line)
    return lines


def words_from_segments(segments):
    words = []
    for seg in segments:
        if seg.get("words"):
            for w in seg["words"]:
                words.append(Word(w["word"].strip(), float(w["start"]), float(w["end"])))
            continue
        tokens = seg.get("text", "").split()
        if not tokens:
            continue
        start, end = float(seg["start"]), float(seg["end"])
        total = sum(len(t) for t in tokens)
        t = start
        for tok in tokens:
            dur = (end - start) * len(tok) / total
            words.append(Word(tok, t, t + dur))
            t += dur
    return words


def rows_to_cues(rows, rules=None):
    """rows: list of (start, end, text) from the editor table."""
    rules = rules or SegmentRules()
    cues, problems = [], []
    for i, (start, end, text) in enumerate(rows, start=1):
        text = str(text or "").strip()
        if not text:
            continue
        if end <= start:
            problems.append(f"Row {i}: end time must be after start time.")
            continue
        wrapped = "\n".join(wrap_lines(text, rules.max_chars, rules.max_lines))
        cues.append(Cue(float(start), float(end), wrapped))
    cues.sort(key=lambda c: c.start)
    return fix_timing(cues, rules), problems
