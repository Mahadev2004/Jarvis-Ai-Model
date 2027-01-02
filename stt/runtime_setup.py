"""Install the decoder separately from Gemini Live's Python dependencies."""
import subprocess
import sys
from .tinyasr_local import RUNTIME, TinyASR

if __name__ == '__main__':
    subprocess.run([sys.executable, '-m', 'pip', 'install', '--disable-pip-version-check',
                    '--upgrade','--target',str(RUNTIME),'wasmtime==36.0.0'], check=True)
    TinyASR()
