import re
from dataclasses import dataclass


def normalize(text):
    text = text.lower().replace("’", "'")
    text = re.sub(r"[^a-z0-9' ]+", " ", text)
    return [w.strip("'") for w in text.split() if w.strip("'")]


@dataclass
class WERResult:
    wer: float
    substitutions: int
    deletions: int
    insertions: int
    ref_words: int

    @property
    def accuracy(self):
        return max(0.0, 1.0 - self.wer)


def word_error_rate(reference, hypothesis):
    ref, hyp = normalize(reference), normalize(hypothesis)
    n, m = len(ref), len(hyp)
    # table[i][j] = (errors, S, D, I) to turn the first i reference words into the first j words
    table = [[(0, 0, 0, 0)] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        table[i][0] = (i, 0, i, 0)
    for j in range(1, m + 1):
        table[0][j] = (j, 0, 0, j)
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            if ref[i - 1] == hyp[j - 1]:
                table[i][j] = table[i - 1][j - 1]
                continue
            e, s, d, ins = table[i - 1][j - 1]
            substitute = (e + 1, s + 1, d, ins)
            e, s, d, ins = table[i - 1][j]
            delete = (e + 1, s, d + 1, ins)
            e, s, d, ins = table[i][j - 1]
            insert = (e + 1, s, d, ins + 1)
            table[i][j] = min(substitute, delete, insert, key=lambda t: t[0])
    errors, s, d, ins = table[n][m]
    wer = errors / n if n else float(m > 0)
    return WERResult(wer, s, d, ins, n)


def readability_report(cues, max_chars=42, max_cps=20.0):
    if not cues:
        return {"cues": 0}
    lines = [ln for c in cues for ln in c.text.split("\n")]
    cps = [c.chars_per_second for c in cues if c.duration > 0]
    return {
        "cues": len(cues),
        "avg_duration_s": round(sum(c.duration for c in cues) / len(cues), 2),
        "avg_chars_per_second": round(sum(cps) / len(cps), 1) if cps else None,
        "cues_too_fast": sum(1 for x in cps if x > max_cps),
        "lines_too_long": sum(1 for ln in lines if len(ln) > max_chars),
        "max_lines_per_cue": max(len(c.text.split("\n")) for c in cues),
        "overlapping_cues": sum(1 for a, b in zip(cues, cues[1:]) if a.end > b.start),
    }
