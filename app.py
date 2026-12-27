import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st

from hwys import media, subtitles
from hwys.evaluate import readability_report, word_error_rate
from hwys.pipeline import generate_subtitles
from hwys.segmenter import SegmentRules, rows_to_cues
from hwys.transcribe import MODEL_SIZES

st.set_page_config(page_title="Hear What You See", page_icon="🎬", layout="wide")

if "workdir" not in st.session_state:
    st.session_state.workdir = tempfile.mkdtemp(prefix="hwys_")
for key in ["cues", "file_id", "video_path", "timings", "language", "burned"]:
    st.session_state.setdefault(key, None)
WORKDIR = Path(st.session_state.workdir)


def cues_to_table(cues):
    return pd.DataFrame({
        "Start (s)": [round(c.start, 2) for c in cues],
        "End (s)": [round(c.end, 2) for c in cues],
        "Text": [c.text.replace("\n", " ") for c in cues],
    })


with st.sidebar:
    st.header("Settings")
    model_size = st.selectbox("Whisper model", MODEL_SIZES, index=MODEL_SIZES.index("base.en"),
                              help="Bigger models are more accurate but slower.")
    lang_choice = st.selectbox("Language", ["English", "Auto-detect"],
                               disabled=model_size.endswith(".en"))
    language = "en" if (lang_choice == "English" or model_size.endswith(".en")) else None
    st.subheader("Subtitle layout")
    max_chars = st.slider("Max characters per line", 20, 60, 42)
    max_lines = st.radio("Max lines per subtitle", [1, 2], index=1, horizontal=True)
    max_duration = st.slider("Max seconds on screen", 2.0, 10.0, 6.0, 0.5)
    rules = SegmentRules(max_chars=max_chars, max_lines=max_lines, max_duration=max_duration)

st.title("🎬 Hear What You See")
st.write("Upload a short video to generate time-synced subtitles. "
         "Preview them, fix mistakes, and export an .srt file or a subtitled video.")

uploaded = st.file_uploader("Choose a video", type=["mp4", "mov", "mkv", "avi", "webm", "m4v"])
if uploaded is None:
    st.stop()

file_id = f"{uploaded.name}-{uploaded.size}"
if st.session_state.file_id != file_id:
    video_path = WORKDIR / f"input{Path(uploaded.name).suffix.lower()}"
    video_path.write_bytes(uploaded.getbuffer())
    st.session_state.update(file_id=file_id, video_path=str(video_path),
                            cues=None, timings=None, burned=None)

video_path = Path(st.session_state.video_path)

try:
    info = media.probe(video_path)
except media.MediaError as err:
    st.error(str(err))
    st.stop()

c1, c2, c3 = st.columns(3)
c1.metric("Duration", f"{info['duration'] / 60:.1f} min")
c2.metric("Resolution", f"{info['width']}x{info['height']}" if info["width"] else "-")
c3.metric("Audio track", "Yes" if info["has_audio"] else "No")
if not info["has_audio"]:
    st.error("This video has no audio track, so there is nothing to transcribe.")
if info["duration"] > 10 * 60:
    st.warning("This video is longer than 10 minutes, so transcription may be slow.")

if st.button("Generate subtitles", type="primary", disabled=not info["has_audio"]):
    bar = st.progress(0.0, text="Starting...")
    try:
        result = generate_subtitles(video_path, model_size, language, rules,
                                    progress=lambda msg, frac: bar.progress(frac, text=msg))
    except Exception as err:
        bar.empty()
        st.error(f"Could not generate subtitles: {err}")
        st.stop()
    st.session_state.update(cues=result.cues, timings=result.timings,
                            language=result.language, burned=None)
    if not result.cues:
        st.warning("No speech was detected in this video.")

cues = st.session_state.cues
if not cues:
    st.video(str(video_path))
    st.stop()

t = st.session_state.timings or {}
st.success(f"Generated {len(cues)} subtitles (language: {st.session_state.language}) in "
           f"{sum(t.values()):.1f} s: audio {t.get('audio_extraction', 0):.1f} s, "
           f"speech-to-text {t.get('transcription', 0):.1f} s.")

tab_preview, tab_edit, tab_export, tab_quality = st.tabs(
    ["Preview", "Edit", "Export", "Quality check"])

with tab_preview:
    st.video(str(video_path), subtitles=subtitles.to_vtt(cues).encode("utf-8"))
    st.caption("Turn on captions (CC) in the player if they are not showing.")
    with st.expander("Full transcript"):
        st.write(subtitles.to_plain_text(cues))

with tab_edit:
    st.write("Fix words or timings in the table, then press **Apply changes**.")
    edited = st.data_editor(
        cues_to_table(cues), num_rows="dynamic", use_container_width=True, key="editor",
        column_config={
            "Start (s)": st.column_config.NumberColumn(min_value=0.0, step=0.1, format="%.2f"),
            "End (s)": st.column_config.NumberColumn(min_value=0.0, step=0.1, format="%.2f"),
            "Text": st.column_config.TextColumn(width="large"),
        })
    if st.button("Apply changes"):
        rows = edited.dropna(subset=["Start (s)", "End (s)"]).values.tolist()
        new_cues, problems = rows_to_cues(rows, rules)
        for p in problems:
            st.error(p)
        if not problems:
            st.session_state.cues = new_cues
            st.session_state.burned = None
            st.rerun()

with tab_export:
    stem = Path(uploaded.name).stem
    st.subheader("Subtitle files")
    e1, e2, e3 = st.columns(3)
    e1.download_button("Download .srt", subtitles.to_srt(cues), f"{stem}.srt", "text/plain")
    e2.download_button("Download .vtt", subtitles.to_vtt(cues), f"{stem}.vtt", "text/vtt")
    e3.download_button("Download transcript .txt", subtitles.to_plain_text(cues),
                       f"{stem}_transcript.txt", "text/plain")

    st.subheader("Video with subtitles burned in")
    font_size = st.slider("Font size", 12, 36, 18)
    if st.button("Create subtitled video"):
        srt_path = subtitles.save(cues, WORKDIR / "subs.srt")
        out_path = WORKDIR / f"{stem}_subtitled.mp4"
        with st.spinner("Rendering video with FFmpeg..."):
            try:
                media.burn_subtitles(video_path, srt_path, out_path, font_size=font_size)
                st.session_state.burned = str(out_path)
            except media.MediaError as err:
                st.error(str(err))
    if st.session_state.burned:
        burned = Path(st.session_state.burned)
        st.video(str(burned))
        st.download_button("Download subtitled video", burned.read_bytes(), burned.name, "video/mp4")

with tab_quality:
    st.subheader("Readability")
    report = readability_report(cues, max_chars=rules.max_chars)
    q1, q2, q3, q4 = st.columns(4)
    q1.metric("Subtitles", report["cues"])
    q2.metric("Avg. time on screen", f"{report['avg_duration_s']} s")
    q3.metric("Avg. reading speed", f"{report['avg_chars_per_second']} chars/s",
              help="Guidelines suggest staying under about 17-20 characters per second.")
    q4.metric("Too-fast subtitles", report["cues_too_fast"])
    if report["lines_too_long"] or report["overlapping_cues"]:
        st.warning(f"{report['lines_too_long']} line(s) too long, "
                   f"{report['overlapping_cues']} overlapping subtitle(s).")

    st.subheader("Accuracy (Word Error Rate)")
    reference = st.text_area("Paste the correct transcript to measure accuracy", height=150)
    if reference.strip():
        w = word_error_rate(reference, subtitles.to_plain_text(cues))
        a1, a2, a3 = st.columns(3)
        a1.metric("WER", f"{w.wer:.1%}")
        a2.metric("Word accuracy", f"{w.accuracy:.1%}")
        a3.metric("Reference words", w.ref_words)
        st.caption(f"Substitutions: {w.substitutions} · Deletions: {w.deletions} · "
                   f"Insertions: {w.insertions}")
