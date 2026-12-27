import argparse
import json
from pathlib import Path

from hwys import media, subtitles
from hwys.evaluate import readability_report, word_error_rate
from hwys.pipeline import generate_subtitles
from hwys.segmenter import SegmentRules
from hwys.transcribe import MODEL_SIZES


def print_progress(message, fraction):
    print(f"[{fraction:4.0%}] {message}")


def main():
    parser = argparse.ArgumentParser(description="Hear What You See - subtitle generator")
    parser.add_argument("video")
    parser.add_argument("--model", default="base.en", choices=MODEL_SIZES)
    parser.add_argument("--language", default="en", help="language code, or 'auto'")
    parser.add_argument("--max-chars", type=int, default=42)
    parser.add_argument("--max-duration", type=float, default=6.0)
    parser.add_argument("--vtt", action="store_true", help="also save a .vtt file")
    parser.add_argument("--burn", action="store_true", help="also save a video with subtitles burned in")
    parser.add_argument("--reference", help="text file with the correct transcript (for WER)")
    parser.add_argument("--json", help="save a summary of the run to this file")
    args = parser.parse_args()

    video = Path(args.video)
    rules = SegmentRules(max_chars=args.max_chars, max_duration=args.max_duration)
    language = None if args.language == "auto" else args.language

    result = generate_subtitles(video, args.model, language, rules, progress=print_progress)

    srt_path = subtitles.save(result.cues, video.with_suffix(".srt"))
    print(f"Saved {srt_path} ({len(result.cues)} subtitles)")
    if args.vtt:
        print(f"Saved {subtitles.save(result.cues, video.with_suffix('.vtt'))}")
    if args.burn:
        out = media.burn_subtitles(video, srt_path, video.with_name(f"{video.stem}_subtitled.mp4"))
        print(f"Saved {out}")

    summary = {
        "video": video.name,
        "model": args.model,
        "duration_s": round(media.probe(video)["duration"], 2),
        "timings_s": {k: round(v, 2) for k, v in result.timings.items()},
        "readability": readability_report(result.cues, args.max_chars),
    }
    if args.reference:
        reference = Path(args.reference).read_text(encoding="utf-8")
        w = word_error_rate(reference, subtitles.to_plain_text(result.cues))
        summary["wer"] = {"wer": round(w.wer, 4), "substitutions": w.substitutions,
                          "deletions": w.deletions, "insertions": w.insertions,
                          "reference_words": w.ref_words}
    print(json.dumps(summary, indent=2))
    if args.json:
        Path(args.json).write_text(json.dumps(summary, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
