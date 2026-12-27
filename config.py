from pathlib import Path

LLM_MODEL_PATH = str(Path(__file__).resolve().parent / "models" / "llm" / "Llama-3-8B-Instruct.Q4_K_M.gguf")

AUDIO_INPUT_DEVICE: int | None = None   # set device index (e.g. 26) to lock mic
