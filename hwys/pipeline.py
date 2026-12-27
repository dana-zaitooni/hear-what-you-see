import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import media, transcribe
from .segmenter import build_cues, words_from_segments


@dataclass
class Result:
    cues: list
    language: str
    raw_text: str
    timings: dict = field(default_factory=dict)


def no_progress(message, fraction):
    pass


def generate_subtitles(video_path, model_size="base.en", language="en", rules=None,
                       progress=no_progress):
    timings = {}

    with tempfile.TemporaryDirectory() as tmp:
        t0 = time.perf_counter()
        progress("Extracting audio with FFmpeg...", 0.05)
        wav = media.extract_audio(video_path, Path(tmp) / "audio.wav")
        timings["audio_extraction"] = time.perf_counter() - t0

        t0 = time.perf_counter()
        progress(f"Transcribing speech with Whisper ({model_size})...", 0.2)
        result = transcribe.transcribe(wav, model_size=model_size, language=language)
        timings["transcription"] = time.perf_counter() - t0

    t0 = time.perf_counter()
    progress("Building subtitles...", 0.9)
    words = words_from_segments(result.get("segments", []))
    cues = build_cues(words, rules)
    timings["segmentation"] = time.perf_counter() - t0

    progress("Done", 1.0)
    return Result(cues, result.get("language", language or "?"),
                  result.get("text", "").strip(), timings)
