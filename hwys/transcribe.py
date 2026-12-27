MODEL_SIZES = ["tiny", "tiny.en", "base", "base.en", "small", "small.en", "medium", "medium.en"]

loaded_models = {}


def load_model(size="base.en"):
    if size not in loaded_models:
        try:
            import whisper
        except ImportError:
            raise RuntimeError("Whisper is not installed. Run: pip install -U openai-whisper")
        loaded_models[size] = whisper.load_model(size)
    return loaded_models[size]


def transcribe(audio_path, model_size="base.en", language="en"):
    model = load_model(model_size)
    if model_size.endswith(".en"):
        language = "en"
    return model.transcribe(
        str(audio_path),
        language=language,
        word_timestamps=True,
        condition_on_previous_text=False,
        fp16=False,
        verbose=False,
    )
