import json
import shutil
import subprocess
import tempfile
from pathlib import Path

SAMPLE_RATE = 16000


class MediaError(RuntimeError):
    pass


def check_ffmpeg():
    for tool in ("ffmpeg", "ffprobe"):
        if shutil.which(tool) is None:
            raise MediaError(f"'{tool}' was not found. Install FFmpeg and add it to your PATH.")


def run(cmd, cwd=None):
    result = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd)
    if result.returncode != 0:
        last_lines = "\n".join(result.stderr.strip().splitlines()[-5:])
        raise MediaError(f"FFmpeg failed:\n{last_lines}")
    return result


def probe(video_path):
    check_ffmpeg()
    out = run(["ffprobe", "-v", "error", "-print_format", "json",
               "-show_format", "-show_streams", str(video_path)]).stdout
    info = json.loads(out)
    streams = info.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), {})
    return {
        "duration": float(info.get("format", {}).get("duration", 0.0)),
        "has_audio": any(s.get("codec_type") == "audio" for s in streams),
        "width": video.get("width"),
        "height": video.get("height"),
    }


def extract_audio(video_path, wav_path):
    check_ffmpeg()
    if not probe(video_path)["has_audio"]:
        raise MediaError("This video has no audio track, so there is nothing to transcribe.")
    wav_path = Path(wav_path)
    # -vn: no video, -ac 1: mono, -ar 16000: 16 kHz, pcm_s16le: 16-bit WAV
    run(["ffmpeg", "-y", "-i", str(video_path), "-vn", "-ac", "1",
         "-ar", str(SAMPLE_RATE), "-c:a", "pcm_s16le", str(wav_path)])
    return wav_path


def burn_subtitles(video_path, srt_path, out_path, font_size=18):
    check_ffmpeg()
    out_path = Path(out_path).resolve()
    style = (f"FontSize={font_size},PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,"
             "BorderStyle=1,Outline=2,Shadow=0,MarginV=24")
    # scale keeps width/height even, which the H.264 encoder requires
    vf = f"subtitles=subs.srt:force_style='{style}',scale=trunc(iw/2)*2:trunc(ih/2)*2"
    # the subtitles filter cannot handle paths with ' or :, so use a copy with a simple name
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copy(srt_path, Path(tmp) / "subs.srt")
        run(["ffmpeg", "-y", "-i", str(Path(video_path).resolve()), "-vf", vf,
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
             "-c:a", "aac", str(out_path)], cwd=tmp)
    return out_path
