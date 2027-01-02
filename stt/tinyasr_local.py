"""Offline TinyASR. The upstream single-threaded WASM has only a clock import."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from contextlib import contextmanager
from threading import Lock

MANIFEST = json.loads(Path(__file__).with_name('tinyasr.json').read_text())
REV = MANIFEST['revision']
HOME = Path(os.environ.get('LOCALAPPDATA') or Path.home()) / 'JarvisAbhay' / 'tinyasr'
CACHE = HOME / REV
PACKS = {'en': 'en-ru-uk.tzf.gz', 'hi': 'hi-mr-ur.tzf.gz'}
RUNTIME = HOME / ('wasm-' + sys.implementation.cache_tag)


def checked(path, size, digest):
    if not path.is_file() or path.stat().st_size != size:
        return False
    h = hashlib.sha1(f'blob {size}\0'.encode())
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024*512), b''):
            h.update(chunk)
    return h.hexdigest() == digest


def prepare():
    import urllib.request
    CACHE.mkdir(parents=True, exist_ok=True)
    for name, (size, digest) in MANIFEST['files'].items():
        path = CACHE / Path(name).name
        if checked(path, size, digest):
            continue
        print('Fetching', path.name, flush=True)
        url = f'https://raw.githubusercontent.com/dkaraush/tinyasr/{REV}/{name}'
        with tempfile.TemporaryDirectory(dir=CACHE) as td:
            temp = Path(td)/'download'
            with urllib.request.urlopen(url, timeout=90) as src, temp.open('wb') as out:
                while out.tell() <= size:
                    data = src.read(512*1024)
                    if not data:
                        break
                    out.write(data)
            if not checked(temp, size, digest):
                raise ValueError('TinyASR download incomplete or corrupt: ' + name)
            temp.replace(path)


def asset(name):
    path = CACHE / Path(name).name
    if not checked(path, *MANIFEST['files'][name]):
        raise FileNotFoundError(f'Run Setup-TinyASR.cmd to prepare {path.name}')
    data = path.read_bytes()
    return gzip.decompress(data) if name.endswith('.gz') else data


def choose(scores, previous):
    best = max(scores, key=scores.get)
    return best if scores[best] >= .4 else previous


class TinyASR:
    name = 'TinyASR'
    def __init__(self, language='auto'):
        if language not in ('auto','hi','en','hi-Deva'):
            raise ValueError('TinyASR pack unavailable for '+language)
        if RUNTIME.is_dir() and str(RUNTIME) not in sys.path:
            sys.path.append(str(RUNTIME))
        import wasmtime as wt
        self.language = language
        self.last = 'en'
        self.lock = Lock()
        self.store = wt.Store()
        module = wt.Module(self.store.engine, asset('web/tinyasr.wasm'))
        clock = wt.Func(self.store, wt.FuncType([], [wt.ValType.f64()]), time.monotonic)
        self.exports = wt.Instance(self.store, module, [clock]).exports(self.store)
        self.memory = self.exports['memory']
        self.models = {}
        if language == 'auto':
            with self.buffer(asset('models/tinylid.bin.gz')) as (ptr, n):
                self.lid = self.call('tinylid_load',ptr,n)
            if not self.lid:
                raise ValueError('TinyLID could not load')
            self.count = self.call('tinylid_num_languages',self.lid)
            codes = [self.string(self.call('tinylid_language',self.lid,i)) for i in range(self.count)]
            self.indices = {code:codes.index(code) for code in PACKS}
        self.model(self.last if language=='auto' else language)

    def call(self, name, *args):
        return self.exports[name](self.store,*args)

    @contextmanager
    def buffer(self, data):
        n = len(data)
        ptr = self.call('tinyasr_alloc',n)
        if not ptr:
            raise MemoryError('TinyASR buffer')
        try:
            self.memory.write(self.store,data,ptr)
            yield ptr,n
        finally:
            self.call('tinyasr_dealloc',ptr,n)

    def string(self, ptr):
        if not ptr:
            return ''
        data = self.memory.read(self.store,ptr,ptr+65536)
        return data.split(b'\0',1)[0].decode('utf8')

    def model(self, language):
        code = language.split('-')[0]
        if code not in self.models:
            with self.buffer(asset('models/'+PACKS[code])) as speech, \
                 self.buffer(asset('models/silero_vad.onnx.gz')) as vad, \
                 self.buffer(bytes(512)) as err:
                handle = self.call('tinyasr_load',*speech,*vad,*err)
                if not handle:
                    raise ValueError(self.string(err[0]) or 'TinyASR load failed')
                self.models[code] = handle
        return self.models[code]

    def detect(self, ptr, count):
        import numpy as np
        with self.buffer(bytes(4*self.count)) as (out,n):
            if self.call('tinylid_predict',self.lid,ptr,count,16000,0,out):
                return self.last
            scores = np.frombuffer(self.memory.read(self.store,out,out+n),dtype='<f4')
            return choose({c:float(scores[i]) for c,i in self.indices.items()},self.last)

    def transcribe(self, samples):
        import numpy as np
        pcm = np.asarray(samples,dtype='<f4')
        if pcm.ndim!=1 or not np.isfinite(pcm).all():
            raise ValueError('Expected finite mono PCM at 16000 Hz')
        if len(pcm)<4000 or not np.any(pcm):
            return ''
        with self.lock, self.buffer(pcm.clip(-1,1).tobytes()) as (ptr,_):
            lang = self.detect(ptr,len(pcm)) if self.language=='auto' else self.language
            model = self.model(lang)
            with self.buffer(lang.encode()+b'\0') as (code,_), self.buffer(bytes(512)) as err:
                job = self.call('tinyasr_file_new',model,code,4,*err)
                if not job:
                    raise ValueError(self.string(err[0]) or 'TinyASR decoder unavailable')
            try:
                words = []
                for offset in range(0,len(pcm)+80000,80000):
                    if offset<len(pcm):
                        self.call('tinyasr_file_push',job,ptr+offset*4,min(80000,len(pcm)-offset))
                    else:
                        self.call('tinyasr_file_finish',job)
                    while result := self.call('tinyasr_file_next',job):
                        words.extend(json.loads(self.string(result)))
                if words:
                    self.last = lang
                return ''.join(('' if w.get('join') else ' ')+w['text'] for w in words).strip()
            finally:
                self.call('tinyasr_file_free',job)
