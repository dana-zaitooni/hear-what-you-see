import argparse
import csv
from pathlib import Path

from hwys import media, subtitles
from hwys.evaluate import readability_report, word_error_rate
from hwys.pipeline import generate_subtitles

VIDEO_TYPES = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"}


def main():
    parser = argparse.ArgumentParser(description="Run every video in a folder and save a results table")
    parser.add_argument("folder", help="folder with clip.mp4 + clip.txt (correct transcript) pairs")
    parser.add_argument("--models", nargs="+", default=["base.en"])
    parser.add_argument("--out", default="results.csv")
    args = parser.parse_args()

    rows = []
    for video in sorted(Path(args.folder).iterdir()):
        reference = video.with_suffix(".txt")
        if video.suffix.lower() not in VIDEO_TYPES or not reference.exists():
            continue
        for model in args.models:
            print(f"{video.name} with {model}...")
            result = generate_subtitles(video, model)
            subtitles.save(result.cues, video.with_name(f"{video.stem}_{model}.srt"))
            w = word_error_rate(reference.read_text(encoding="utf-8"), subtitles.to_plain_text(result.cues))
            report = readability_report(result.cues)
            rows.append({
                "clip": video.name,
                "length_s": round(media.probe(video)["duration"], 1),
                "model": model,
                "wer_pct": round(w.wer * 100, 1),
                "substitutions": w.substitutions,
                "deletions": w.deletions,
                "insertions": w.insertions,
                "reference_words": w.ref_words,
                "processing_s": round(sum(result.timings.values()), 1),
                "transcription_s": round(result.timings["transcription"], 1),
                "subtitles": report.get("cues", 0),
                "avg_chars_per_s": report.get("avg_chars_per_second"),
                "too_fast": report.get("cues_too_fast", 0),
            })
            print(f"  WER {rows[-1]['wer_pct']}%, {rows[-1]['processing_s']} s")

    if not rows:
        print("No clip/transcript pairs found.")
        return
    with open(args.out, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    print(f"Saved {args.out}")


if __name__ == "__main__":
    main()
