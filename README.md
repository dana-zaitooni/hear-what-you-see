# Hear What You See: Automatic Subtitle Generator

CPIT-380 Multimedia Technologies, Group Project (Section HAR, Group 2)

Takes a short video, transcribes the speech with OpenAI Whisper, groups the words into
time-synced subtitles, and lets you preview, edit and export them (.srt, .vtt, .txt, or a
video with subtitles burned in).

## Install

Requires Python 3.9 to 3.12 and FFmpeg (`ffmpeg -version` should work in a terminal).

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

The first run of each Whisper model downloads its weights (base.en is about 140 MB).

## Run

```bash
streamlit run app.py
```

Command line:

```bash
python cli.py video.mp4
python cli.py video.mp4 --model small.en --vtt --burn
python cli.py video.mp4 --reference transcript.txt --json result.json
```

Accuracy test for a whole folder (each clip needs a .txt file with the same name holding the
correct transcript):

```bash
python batch_test.py test_clips --models base.en small.en --out results.csv
```

Tests:

```bash
python -m pytest -v
```

## Project structure

```
app.py               Streamlit user interface
cli.py               command-line interface
batch_test.py        runs all test clips in a folder and saves a results table
hwys/media.py        FFmpeg: read video info, extract 16 kHz mono audio, burn subtitles
hwys/transcribe.py   Whisper speech-to-text with word timestamps
hwys/segmenter.py    groups words into subtitles; applies edits from the editor
hwys/subtitles.py    subtitle data, SRT/VTT writing and reading
hwys/evaluate.py     Word Error Rate and readability checks
hwys/pipeline.py     runs the steps in order and times each one
tests/test_core.py   automated tests
```
