import shutil
import subprocess
import wave

import pytest

from hwys import media, pipeline, subtitles, transcribe
from hwys.evaluate import readability_report, word_error_rate
from hwys.segmenter import SegmentRules, Word, build_cues, rows_to_cues, words_from_segments, wrap_lines
from hwys.subtitles import Cue


def make_words(text, start=0.0, word_dur=0.3, gap=0.05):
    words, t = [], start
    for tok in text.split():
        words.append(Word(tok, t, t + word_dur))
        t += word_dur + gap
    return words


def make_video(path, size="640x360", seconds=4, audio=True, codec="libx264"):
    cmd = ["ffmpeg", "-y", "-f", "lavfi", "-i", f"testsrc=size={size}:rate=25"]
    if audio:
        cmd += ["-f", "lavfi", "-i", "sine=frequency=440", "-c:a", "aac", "-shortest"]
    cmd += ["-c:v", codec, "-t", str(seconds), str(path)]
    subprocess.run(cmd, check=True, capture_output=True)
    return path


# timestamps and file formats

def test_srt_time_format():
    assert subtitles.format_srt_time(0) == "00:00:00,000"
    assert subtitles.format_srt_time(3661.5) == "01:01:01,500"
    assert subtitles.format_vtt_time(12.345) == "00:00:12.345"


def test_srt_roundtrip():
    cues = [Cue(0.5, 2.0, "Hello there."), Cue(2.5, 4.25, "Two\nlines")]
    back = subtitles.parse_srt(subtitles.to_srt(cues))
    assert [(c.start, c.end, c.text) for c in back] == [(0.5, 2.0, "Hello there."),
                                                        (2.5, 4.25, "Two\nlines")]


def test_vtt_header_and_load(tmp_path):
    p = subtitles.save([Cue(1, 2, "Hi")], tmp_path / "x.vtt")
    assert p.read_text().startswith("WEBVTT")
    assert subtitles.load(p)[0].text == "Hi"


# segmentation

def test_cues_respect_line_and_length_limits():
    text = ("Today we are going to talk about multimedia systems and how audio "
            "video and text work together in modern applications that people use every day")
    for c in build_cues(make_words(text)):
        lines = c.text.split("\n")
        assert len(lines) <= 2
        assert all(len(ln) <= 42 for ln in lines)
        assert c.duration <= 6.0 + 1e-6


def test_pause_starts_new_cue():
    words = make_words("Hello everyone") + make_words("welcome back", start=5.0)
    assert [c.text for c in build_cues(words)] == ["Hello everyone", "welcome back"]


def test_sentence_end_closes_cue():
    cues = build_cues(make_words("This is the first sentence here. And this is the second one."))
    assert cues[0].text.replace("\n", " ") == "This is the first sentence here."


def test_title_abbreviation_does_not_end_sentence():
    cues = build_cues(make_words("Welcome everyone, today our guest is Dr. Ahmed from KAU."))
    assert "Dr. Ahmed" in cues[0].text.replace("\n", " ")


def test_no_overlap_and_min_duration():
    words = [Word("Hi", 0.0, 0.2), Word("there.", 0.25, 0.4), Word("Next", 0.9, 1.2)]
    cues = build_cues(words, SegmentRules(pause_split=0.3))
    for a, b in zip(cues, cues[1:]):
        assert a.end <= b.start
    assert cues[-1].duration >= 1.0 - 1e-9


def test_no_words_gives_no_cues():
    assert build_cues([]) == []


def test_wrap_balances_lines():
    lines = wrap_lines("The quick brown fox jumps over the lazy dog near the river bank", 42)
    assert len(lines) == 2
    assert abs(len(lines[0]) - len(lines[1])) < 12


def test_words_from_segments_without_word_timestamps():
    words = words_from_segments([{"start": 0.0, "end": 2.0, "text": " one two three four"}])
    assert [w.text for w in words] == ["one", "two", "three", "four"]
    assert words[0].start == 0.0 and abs(words[-1].end - 2.0) < 1e-9


# editor

def test_editor_rejects_end_before_start():
    cues, problems = rows_to_cues([(0.0, 2.0, "Fine"), (5.0, 4.0, "Broken")])
    assert len(cues) == 1 and problems == ["Row 2: end time must be after start time."]


def test_editor_sorts_wraps_and_removes_overlap():
    rows = [(3.0, 5.0, "second"), (0.0, 4.0, "a long first line that will need to be wrapped onto two lines")]
    cues, problems = rows_to_cues(rows)
    assert problems == []
    assert cues[0].start == 0.0 and "\n" in cues[0].text
    assert cues[0].end <= cues[1].start


# accuracy

def test_wer_basic():
    r = word_error_rate("the cat sat on the mat", "the cat sat on a mat")
    assert r.substitutions == 1 and r.deletions == 0 and r.insertions == 0
    assert abs(r.wer - 1 / 6) < 1e-9


def test_wer_ignores_case_and_punctuation():
    assert word_error_rate("Hello, World!", "hello world").wer == 0.0


def test_wer_deletions_insertions():
    r = word_error_rate("a b c d", "a c d e")
    assert r.deletions == 1 and r.insertions == 1


def test_readability_report():
    rep = readability_report([Cue(0, 2, "short"), Cue(2.1, 2.2, "x" * 60)])
    assert rep["cues"] == 2 and rep["cues_too_fast"] == 1 and rep["lines_too_long"] == 1


# audio / video (need FFmpeg)

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="FFmpeg not installed")


@pytest.fixture
def sample_video(tmp_path):
    return make_video(tmp_path / "sample.mp4")


@needs_ffmpeg
def test_extract_audio_is_16k_mono(sample_video, tmp_path):
    wav = media.extract_audio(sample_video, tmp_path / "a.wav")
    with wave.open(str(wav)) as w:
        assert w.getframerate() == 16000 and w.getnchannels() == 1


@needs_ffmpeg
def test_video_without_audio_is_rejected(tmp_path):
    path = make_video(tmp_path / "silent.mp4", seconds=1, audio=False)
    with pytest.raises(media.MediaError):
        media.extract_audio(path, tmp_path / "a.wav")


@needs_ffmpeg
def test_burn_works_with_odd_size_video(tmp_path):
    video = make_video(tmp_path / "odd.mkv", size="641x361", seconds=2, codec="mpeg4")
    srt = subtitles.save([Cue(0.2, 1.5, "Odd size")], tmp_path / "s.srt")
    out = media.burn_subtitles(video, srt, tmp_path / "out.mp4")
    assert media.probe(out)["width"] == 640


@needs_ffmpeg
def test_burn_works_with_apostrophe_in_path(sample_video, tmp_path):
    srt = subtitles.save([Cue(0.2, 1.5, "Hello")], tmp_path / "Sara's clip.srt")
    out = media.burn_subtitles(sample_video, srt, tmp_path / "Sara's clip_subtitled.mp4")
    assert out.exists()


@needs_ffmpeg
def test_full_pipeline_with_fake_model(sample_video, tmp_path, monkeypatch):
    fake = {"text": "Hello and welcome. This is a test.", "language": "en", "segments": [
        {"start": 0.0, "end": 1.6, "text": "Hello and welcome.",
         "words": [{"word": " Hello", "start": 0.0, "end": 0.4},
                   {"word": " and", "start": 0.5, "end": 0.7},
                   {"word": " welcome.", "start": 0.8, "end": 1.6}]},
        {"start": 2.2, "end": 3.6, "text": "This is a test.",
         "words": [{"word": " This", "start": 2.2, "end": 2.5},
                   {"word": " is", "start": 2.6, "end": 2.8},
                   {"word": " a", "start": 2.9, "end": 3.0},
                   {"word": " test.", "start": 3.1, "end": 3.6}]},
    ]}
    monkeypatch.setattr(transcribe, "transcribe", lambda *a, **k: fake)
    result = pipeline.generate_subtitles(sample_video)
    assert [c.text for c in result.cues] == ["Hello and welcome.", "This is a test."]

    srt = subtitles.save(result.cues, tmp_path / "out.srt")
    out = media.burn_subtitles(sample_video, srt, tmp_path / "out.mp4")
    assert out.exists() and media.probe(out)["duration"] > 3
