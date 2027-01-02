"""Opt-in worker. No audio. Optional local preview over the private Qt pipe."""
import base64
import hashlib
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT / "vision"))
from swipes import Swipe, pose

HOME = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "JarvisAbhay" / "air"
VERSION = "0.10.35"
ENV = HOME / ("mp-" + VERSION + "-" + sys.implementation.cache_tag)
PYTHON = ENV / ("Scripts/python.exe" if os.name=="nt" else "bin/python")


def say(text):
    print("AIR "+text,flush=True)


def get_model():
    import urllib.request
    receipt = ROOT / "online/notes/spatial-lab/DEPENDENCY_RECEIPT.json"
    meta = next(r for r in json.loads(receipt.read_text(encoding="utf8")) if r["path"]=="hand_landmarker.task")
    for path in (ROOT/"vision"/meta["path"],HOME/meta["path"]):
        if path.is_file():
            data=path.read_bytes()
            if hashlib.sha256(data).hexdigest()==meta["sha256"]:
                return data
    say("Downloading hand model…")
    with urllib.request.urlopen(meta["source"],timeout=75) as r:
        data=r.read(meta["bytes"]+1)
    if hashlib.sha256(data).hexdigest()!=meta["sha256"]:
        raise ValueError("Hand model verification failed")
    HOME.mkdir(exist_ok=True,parents=True)
    (HOME/meta["path"]).write_bytes(data)
    return data


def prepare():
    import subprocess
    import venv
    marker = ENV/"ready"
    if "--repair" in sys.argv or not marker.is_file() or not PYTHON.is_file():
        say("Installing camera tools for first use…")
        venv.EnvBuilder(with_pip=True).create(ENV)
        subprocess.run([str(PYTHON),"-I","-m","pip","install","--disable-pip-version-check",
                        "--only-binary=:all:","mediapipe=="+VERSION,"opencv-contrib-python<5"],
                       stdout=sys.stderr,check=True)
        marker.touch()


def sources(preferred=0):
    # DirectShow numbering is the one used by JARVIS Live. Try the native
    # stream format before another backend, never renegotiate a running stream.
    for index in dict.fromkeys((preferred, 0, 1, 2)):
        for backend in (("DSHOW", "MSMF") if os.name == "nt" else ("ANY",)):
            yield index, backend


def usable(frame):
    if frame is None or not frame.size:
        return False
    sample = frame[::12, ::12]
    return float(sample.max()) > 10 and float(sample.std()) > 1.5


def open_camera(cv2, preferred=0, start=0):
    blank = False
    for slot, (index, backend) in enumerate(sources(preferred)):
        if slot < start:
            continue
        say(f"TRY {slot} {index} {backend}")
        cam = None
        keep = False
        try:
            cam = cv2.VideoCapture(index, getattr(cv2, "CAP_"+backend))
            if not cam.isOpened():
                continue
            deadline = time.monotonic()+3
            previous = None
            while time.monotonic() < deadline:
                ok, frame = cam.read()
                if ok and usable(frame):
                    sample = frame[::12, ::12].tobytes()
                    if previous is not None and previous != sample:
                        keep = True
                        return cam, frame
                    previous = sample
                if ok:
                    blank = True
                time.sleep(.045)
        except cv2.error:
            pass
        finally:
            if cam is not None and not keep:
                cam.release()
    raise OSError("BlankFeed" if blank else "CameraUnavailable")


def preview(cv2, frame, hands):
    h,w = frame.shape[:2]
    scale = min(256/w, 192/h)
    width,height = max(1,round(w*scale)),max(1,round(h*scale))
    img = cv2.flip(cv2.resize(frame,(width,height),interpolation=cv2.INTER_AREA),1)
    for hand in hands:
        pts = [(round((1-p.x)*(width-1)),round(p.y*(height-1))) for p in hand]
        for chain in ((0,1,2,3,4),(0,5,9,13,17,0),(5,6,7,8),(9,10,11,12),
                      (13,14,15,16),(17,18,19,20)):
            for a,b in zip(chain,chain[1:]):
                cv2.line(img,pts[a],pts[b],(170,244,75),1,cv2.LINE_AA)
        for i,pt in enumerate(pts):
            cv2.circle(img,pt,4 if i==8 else 2,(60,205,255) if i==8 else (255,255,255),-1,cv2.LINE_AA)
    ok,data = cv2.imencode(".jpg",img,[cv2.IMWRITE_JPEG_QUALITY,76])
    if ok:
        return f"FRAME {len(hands)} " + base64.b64encode(data).decode("ascii")


def load_model():
    import mediapipe as mp
    vision=mp.tasks.vision
    options=vision.HandLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_buffer=get_model()),
        running_mode=vision.RunningMode.VIDEO,num_hands=2,
        min_hand_detection_confidence=.65,min_hand_presence_confidence=.65,
        min_tracking_confidence=.65)
    return mp, vision.HandLandmarker.create_from_options(options)


def camera(test=False):
    say("Loading camera driver…")
    import cv2
    import numpy as np
    from concurrent.futures import ThreadPoolExecutor
    cv2.setNumThreads(1)
    if test:
        mp,model=load_model()
        with model:
            image=mp.Image(image_format=mp.ImageFormat.SRGB,data=np.zeros((320,480,3),dtype=np.uint8))
            assert not model.detect_for_video(image,1).hand_landmarks
            from types import SimpleNamespace
            hand=[SimpleNamespace(x=i/22,y=.5) for i in range(21)]
            packet=preview(cv2,np.zeros((480,640,3),dtype=np.uint8),[hand])
            assert packet.startswith("FRAME 1 /9j/")
            say("Model ready")
            return
    preferred,start=map(int,sys.argv[sys.argv.index("--source")+1:][:2]) if "--source" in sys.argv else (0,0)
    if "--phone" in sys.argv:
        class Feed:
            def read(self):
                line=sys.stdin.buffer.readline(525000)
                if not line:raise EOFError()
                data=base64.b64decode(line.strip(),validate=True)
                frame=cv2.imdecode(np.frombuffer(data,dtype=np.uint8),cv2.IMREAD_COLOR)
                return frame is not None,frame
            def release(self):pass
        cam,first=Feed(),None
    else:
        cam,first=open_camera(cv2,preferred,start)
    with ThreadPoolExecutor(max_workers=1) as pool:
        model=None
        try:
            say("LOADING")
            future=pool.submit(load_model)
            last_sample=None
            last_change=time.monotonic()
            next_preview=0
            show_preview="--preview" in sys.argv
            from orb_hands import OrbHands
            tracker=OrbHands() if "--orb" in sys.argv else None
            from hand_mouse import HandMouse,AutoHands
            pointer=AutoHands() if '--auto' in sys.argv else HandMouse() if '--mouse' in sys.argv else None
            detector=Swipe()
            failures=0
            ready=False
            while True:
                start=time.monotonic()
                if first is not None:
                    ok,frame,first=True,first,None
                else:
                    ok,frame=cam.read()
                if not ok or not usable(frame):
                    failures+=1
                    if failures>10:
                        raise OSError("BlankFeed")
                    time.sleep(.1)
                    continue
                failures=0
                sample_bytes=frame[::12,::12].tobytes()
                if sample_bytes!=last_sample:
                    last_change=start
                    last_sample=sample_bytes
                elif start-last_change>3:
                    raise OSError("FrozenFeed")
                h,w=frame.shape[:2]
                if w>480:
                    frame=cv2.resize(frame,(480,round(h*480/w)),interpolation=cv2.INTER_AREA)
                if future is not None and future.done():
                    try:
                        mp,model=future.result()
                    except Exception as exc:
                        say("MODEL_ERROR "+type(exc).__name__)
                    future=None
                if model is None:
                    if show_preview:
                        packet=preview(cv2,frame,[])
                        if packet:say(packet)
                    time.sleep(.09)
                    continue
                image=mp.Image(image_format=mp.ImageFormat.SRGB,data=cv2.cvtColor(frame,cv2.COLOR_BGR2RGB))
                stamp=time.monotonic()
                result=model.detect_for_video(image,int(1000*stamp))
                if not ready:
                    say("READY")
                    ready=True
                hands=result.hand_landmarks
                if show_preview and stamp>=next_preview:
                    packet=preview(cv2,frame,hands)
                    if packet:say(packet)
                    next_preview=stamp+.08
                if tracker is not None:
                    event=tracker.update((label[0].category_name,[(p.x,p.y) for p in hand])
                                         for label, hand in zip(result.handedness,hands) if label)
                    if event:
                        say(" ".join(map(str,event)))
                    time.sleep(max(0,1/22-(time.monotonic()-start)))
                    continue
                if pointer:
                    points=[((1-p.x)*w/h,p.y) for p in hands[0]] if len(hands)==1 else []
                    event=pointer.feed(points,w/h,stamp)
                    if event:say(event)
                    time.sleep(max(0,1/25-(time.monotonic()-start)))
                    continue
                sample=None
                if len(hands)==1:
                    sample=pose([((1-p.x)*w/h,p.y) for p in hands[0]])
                action=detector.feed(sample,stamp)
                if action:
                    say("DO "+action)
                time.sleep(max(0,1/16-(time.monotonic()-start)))
        finally:
            cam.release()
            if model is not None:model.close()


if __name__=="__main__":
    try:
        if "--prepare" in sys.argv:
            prepare()
            say("INSTALLED")
        elif "--probe" in sys.argv:
            import cv2
            cam, frame = open_camera(cv2, int(sys.argv[-1]))
            try:
                if not preview(cv2, frame, []):
                    raise OSError("PreviewUnavailable")
            finally:
                cam.release()
        else:
            say("BOOT")
            if "--parent" in sys.argv and os.name=="nt":
                # Wait on a Windows process handle instead of holding a blocking
                # stdin read across native camera-library initialization.
                import ctypes
                import threading
                from ctypes import wintypes
                kernel=ctypes.WinDLL("kernel32",use_last_error=True)
                kernel.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD]
                kernel.OpenProcess.restype=wintypes.HANDLE
                kernel.WaitForSingleObject.argtypes=[wintypes.HANDLE,wintypes.DWORD]
                kernel.WaitForSingleObject.restype=wintypes.DWORD
                handle=kernel.OpenProcess(0x100000,False,int(sys.argv[sys.argv.index("--parent")+1]))
                if not handle:
                    raise ctypes.WinError(ctypes.get_last_error())
                def watch():
                    kernel.WaitForSingleObject(handle,0xffffffff)
                    os._exit(0)
                threading.Thread(target=watch,daemon=True).start()
            camera("--test" in sys.argv)
    except Exception as error:
        say("ERROR "+(str(error) if str(error) in ("BlankFeed","CameraUnavailable","FrozenFeed") else type(error).__name__))
        raise
