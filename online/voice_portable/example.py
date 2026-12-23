import os
from voice_bridge import VoiceAssistant, OpenAICompatibleLLM

# Compatible with local vLLM/LM Studio or any OpenAI-compatible endpoint.
llm = OpenAICompatibleLLM(
    model=os.getenv("LLM_MODEL", "local-model"),
    base_url=os.getenv("LLM_BASE_URL", "http://localhost:1234/v1"),
    api_key=os.getenv("LLM_API_KEY", "not-needed"),
)
assistant = VoiceAssistant(llm=llm, on_event=lambda kind, text: print(kind, text))
print("Speak into your microphone. Ctrl+C to exit.")
try:
    while True:
        assistant.listen_once()
except KeyboardInterrupt:
    assistant.interrupt()
