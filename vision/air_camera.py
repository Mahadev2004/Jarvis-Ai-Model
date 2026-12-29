"""Opt-in worker. No audio. No image output. Only fixed action names on stdout."""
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
    if not marker.is_file() or not PYTHON.is_file():
        say("Installing camera tools for first use…")
        venv.EnvBuilder(with_pip=True).create(ENV)
        subprocess.run([str(PYTHON),"-I","-m","pip","install","--disable-pip-version-check",
                        "--only-binary=:all:","mediapipe=="+VERSION,"opencv-contrib-python<5"],
                       stdout=sys.stderr,check=True)
        marker.touch()


def camera(test=False):
    import cv2
    import mediapipe as mp
    import numpy as np
    cv2.setNumThreads(1)
    vision=mp.tasks.vision
    options=vision.HandLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_buffer=get_model()),
        running_mode=vision.RunningMode.VIDEO,num_hands=2,
        min_hand_detection_confidence=.65,min_hand_presence_confidence=.65,
        min_tracking_confidence=.65)
    with vision.HandLandmarker.create_from_options(options) as model:
        if test:
            image=mp.Image(image_format=mp.ImageFormat.SRGB,data=np.zeros((320,480,3),dtype=np.uint8))
            assert not model.detect_for_video(image,1).hand_landmarks
            say("Model ready")
            return
        for index in (0,1,2):
            cam=cv2.VideoCapture(index)
            if cam.isOpened():break
            cam.release()
        try:
            if not cam.isOpened():
                raise OSError("Camera unavailable")
            cam.set(cv2.CAP_PROP_FRAME_WIDTH,640)
            cam.set(cv2.CAP_PROP_FRAME_HEIGHT,480)
            cam.set(cv2.CAP_PROP_BUFFERSIZE,1)
            from orb_hands import OrbHands
            tracker=OrbHands() if "--orb" in sys.argv else None
            from hand_mouse import HandMouse,AutoHands
            pointer=AutoHands() if '--auto' in sys.argv else HandMouse() if '--mouse' in sys.argv else None
            detector=Swipe()
            failures=0
            ready=False
            while True:
                start=time.monotonic()
                ok,frame=cam.read()
                if not ok:
                    failures+=1
                    if failures>10:
                        raise OSError("Camera stopped")
                    time.sleep(.1)
                    continue
                failures=0
                if not ready:
                    say("READY")
                    ready=True
                h,w=frame.shape[:2]
                if w>480:
                    frame=cv2.resize(frame,(480,round(h*480/w)),interpolation=cv2.INTER_AREA)
                image=mp.Image(image_format=mp.ImageFormat.SRGB,data=cv2.cvtColor(frame,cv2.COLOR_BGR2RGB))
                stamp=time.monotonic()
                result=model.detect_for_video(image,int(1000*stamp))
                hands=result.hand_landmarks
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


if __name__=="__main__":
    try:
        if "--prepare" in sys.argv:
            prepare()
            say("INSTALLED")
        else:
            if "--watch-parent" in sys.argv:
                import threading
                def watch():
                    sys.stdin.buffer.read()
                    os._exit(0)
                threading.Thread(target=watch,daemon=True).start()
            camera("--test" in sys.argv)
    except Exception as error:
        say("ERROR "+type(error).__name__)
        raise
