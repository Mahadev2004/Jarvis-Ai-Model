"""Local, single-user JARVIS console. No model imports on startup."""
import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import subprocess
import sys
import webbrowser

ROOT = Path(__file__).resolve().parent
APPS = {"notepad": "notepad.exe", "calculator": "calc.exe"}


def model_request(action, text):
    # Short-lived processes keep voice and language weights out of RAM between turns.
    if action == "voice":
        import sounddevice as sd
        from faster_whisper import WhisperModel

        audio = sd.rec(5 * 16000, samplerate=16000, channels=1, dtype="float32")
        sd.wait()
        model = WhisperModel(os.getenv("JARVIS_WHISPER", "tiny"), device="cpu",
                             compute_type="int8", cpu_threads=3, local_files_only=True)
        segments, _ = model.transcribe(audio[:, 0], beam_size=1, vad_filter=True)
        return " ".join(s.text.strip() for s in segments)
    if action == "chat":
        from llama_cpp import Llama

        default = ROOT / "models/llm/Llama-3-8B-Instruct.Q4_K_M.gguf"
        model = Llama(model_path=os.getenv("JARVIS_GGUF", str(default)),
                      n_ctx=1536, n_threads=3, n_batch=128, verbose=False)
        result = model.create_chat_completion(messages=[
            {"role": "system", "content": "You are Jarvis. Answer briefly in the user's language. You cannot run commands."},
            {"role": "user", "content": text}
        ], max_tokens=192)
        return result["choices"][0]["message"]["content"]
    raise ValueError("Unknown action")


def dispatch(action, text):
    if action == "open" and text in APPS:
        if sys.platform != "win32":
            return "Desktop shortcuts require Windows."
        subprocess.Popen([str(Path(os.environ["SystemRoot"]) / "System32" / APPS[text])])
        return "Launched " + text.capitalize() + "."
    if action not in ("chat", "voice"):
        raise ValueError("Unsupported command")
    try:
        job = subprocess.run([sys.executable, "-X", "utf8", str(Path(__file__).resolve()), action],
                             input=text, capture_output=True, encoding="utf-8", timeout=120, check=True)
        return json.loads(job.stdout.splitlines()[-1])
    except subprocess.TimeoutExpired:
        return "Request timed out. Try a smaller local model."
    except (subprocess.CalledProcessError, ValueError, IndexError):
        if action == "voice":
            return "Voice unavailable. Check the microphone, sounddevice and cached Whisper model."
        return "Chat unavailable. Check llama-cpp-python and your JARVIS_GGUF file."


class Console(BaseHTTPRequestHandler):
    @property
    def host(self):
        return "127.0.0.1:" + str(self.server.server_port)

    def reply(self, data, kind):
        self.send_response(200)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path != "/" or self.headers.get("Host") != self.host:
            return self.send_error(404)
        page = (ROOT / "index.html").read_bytes().replace(b'data-local="no"', b'data-local="yes"')
        self.reply(page, "text/html")

    def do_POST(self):
        if (self.path != "/command" or self.headers.get("Host") != self.host
                or self.headers.get("Origin") != "http://" + self.host
                or self.headers.get("Content-Type") != "application/json"):
            return self.send_error(403)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 8192:
                raise ValueError()
            data = json.loads(self.rfile.read(size))
            action, text = data["action"], data["text"]
            if not isinstance(action, str) or not isinstance(text, str) or len(text) > 1000:
                raise ValueError()
            result = dispatch(action, text)
        except (TypeError, ValueError, KeyError):
            return self.send_error(400)
        except OSError:
            result = "The local action failed. Check your installation."
        self.reply(json.dumps(result).encode(), "application/json")


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] in ("voice", "chat"):
        print(json.dumps(model_request(sys.argv[1], sys.stdin.read())))
    else:
        with HTTPServer(("127.0.0.1", 0), Console) as server:
            url = f"http://127.0.0.1:{server.server_port}/"
            print(f"JARVIS Lite • {url} • Ctrl+C to stop", flush=True)
            webbrowser.open(url)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
