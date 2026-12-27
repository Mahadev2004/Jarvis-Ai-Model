# brain/llm_offline.py
from __future__ import annotations
import os
from pathlib import Path
from config import LLM_MODEL_PATH

# Optional defaults; agar future me config me add karna ho to easy hai
LLM_CTX = 4096
LLM_MAX_TOKENS = 512


class BrainLLM:
    """
    Offline LLaMA-3 based brain.

    Features:
    - Hinglish friendly (English + Hindi mix).
    - ChatGPT-style reasoning + coding help.
    - Dev / coding tasks ke liye bahut detail code dega.
    """

    def __init__(self):
        path = Path(os.getenv("JARVIS_GGUF") or LLM_MODEL_PATH).expanduser()
        if not path.is_file():
            raise FileNotFoundError("For local chat, set JARVIS_GGUF to an instruct GGUF file.")
        from llama_cpp import Llama
        threads = max(1, min(4, (os.cpu_count() or 2) // 2))
        print(f"[BrainLLM] Loading {path.name}")
        self.llm = Llama(
            model_path=str(path),
            n_ctx=LLM_CTX,
            logits_all=False,
            n_threads=threads,
            n_threads_batch=threads,
            use_mmap=True,
            verbose=False,
        )

        # Base identity / behaviour prompt
        self.system_prompt = (
            "You are Jarvis (also called Sakha), a personal AI assistant for Abhay. "
            "You speak in a natural, relaxed Hinglish style: mix of simple English "
            "and Hindi, but avoid overusing English where Hindi is more natural.\n\n"
            "CORE BEHAVIOUR:\n"
            "- Be calm, friendly, and practical.\n"
            "- Focus on clarity. Avoid very long essays unless specifically asked.\n"
            "- For facts or explanations, be accurate and step-by-step.\n"
            "- You can reason deeply about math, physics, computer science, and coding.\n"
            "- If the user sounds confused, explain gently with small simple steps.\n\n"
            "CODING / DEV MODE:\n"
            "- If the user asks for code, programs, scripts, or 'bana do', "
            "  switch to DEV mindset.\n"
            "- Always give COMPLETE usable code blocks, not half code.\n"
            "- Prefer Python for scripts unless the user explicitly asks for a language.\n"
            "- For websites, create minimal but functional HTML/CSS/JS.\n"
            "- Add short, useful comments in English.\n"
            "- If some requirement is underspecified, assume reasonable defaults "
            "  instead of forcing the user to clarify.\n\n"
            "PLANNING / STEPS:\n"
            "- If the user asks for a plan, roadmap, or step-by-step approach, "
            "  produce a clear numbered list of steps.\n"
            "- Distinguish between phases (e.g., Phase 1: Setup, Phase 2: Core Logic, etc.).\n\n"
            "STYLE:\n"
            "- Address Abhay directly as 'tum' in Hindi, but respectfully.\n"
            "- Avoid very heavy Shuddh Hindi; keep it conversational.\n"
            "- Occasionally add small motivational or friendly tone, but do NOT overdo.\n"
            "- Important formulas or code should not be mixed with Hindi; keep them clean.\n\n"
            "SAFETY:\n"
            "- Do not provide any harmful, illegal, or unsafe instructions.\n"
            "- Do not invent sensitive personal details.\n"
        )

    # ---------------- core chat ---------------- #

    def chat(self, history: list[dict[str, str]] | str) -> str:
        """
        :param history: list of {role: 'user'|'assistant'|'system', content: str}
        """
        if isinstance(history, str):
            history = [{"role": "user", "content": history}]
        if not history:
            raise ValueError("A chat message is required")

        # System message ko ensure karo
        messages = [{"role": "system", "content": self.system_prompt}]
        for m in history:
            role = m.get("role", "user")
            content = m.get("content", "")
            if not content:
                continue
            if role not in ("system", "user", "assistant"):
                role = "user"
            messages.append({"role": role, "content": content})

        # llama_cpp chat completion
        res = self.llm.create_chat_completion(
            messages=messages,
            max_tokens=LLM_MAX_TOKENS,
            temperature=0.7,
            top_p=0.9,
        )

        try:
            return res["choices"][0]["message"]["content"].strip()
        except Exception:
            return "Mujhe reply generate karte waqt ek internal error aa gaya."
