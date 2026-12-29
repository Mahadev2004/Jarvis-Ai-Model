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
    if not marker.is_file() or not PYTHON.is_file():
        say("Installing camera tools for first use…")
        venv.EnvBuilder(with_pip=True).create(ENV)
        subprocess.run([str(PYTHON),"-I","-m","pip","install","--disable-pip-version-check",
                        "--only-binary=:all:","mediapipe=="+VERSION,"opencv-contrib-python<5"],
                       stdout=sys.stderr,check=True)
        marker.touch()


def open_camera(cv2):
    # Some virtual cameras open successfully but never return an image.
    backends = [cv2.CAP_DSHOW, cv2.CAP_ANY] if os.name == "nt" else [cv2.CAP_ANY]
    for index in range(3):
        for backend in backends:
            say(f"Trying camera {index + 1}…")
            cam = cv2.VideoCapture(index, backend)
            try:
                if cam.isOpened():
                    cam.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                    cam.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                    cam.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                    for _ in range(3):
                        ok, frame = cam.read()
                        if ok and frame is not None and frame.size:
                            return cam, frame
            except cv2.error:
                pass
            cam.release()
    raise OSError("Camera unavailable")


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
            from types import SimpleNamespace
            hand=[SimpleNamespace(x=i/22,y=.5) for i in range(21)]
            packet=preview(cv2,np.zeros((480,640,3),dtype=np.uint8),[hand])
            assert packet.startswith("FRAME 1 /9j/")
            say("Model ready")
            return
        cam,first=open_camera(cv2)
        try:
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
                if not ok or frame is None or not frame.size:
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
