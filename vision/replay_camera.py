"""Windows CI fixture only. Replace the device with a decoded MJPEG stream."""
import os
from pathlib import Path
import runpy
import sys


def make_clip(path):
    import cv2
    import urllib.request
    import numpy as np
    # MediaPipe task test data, used only on CI. No webcam imagery is stored.
    def image(name):
        url='https://storage.googleapis.com/mediapipe-assets/'+name+'.jpg'
        with urllib.request.urlopen(url,timeout=30) as r:
            data=r.read(4_000_000)
        img=cv2.imdecode(np.frombuffer(data,dtype=np.uint8),cv2.IMREAD_COLOR)
        if img is None:raise ValueError('Invalid MediaPipe sample '+name)
        h,w=img.shape[:2]
        scale=min(476/w,430/h)
        return cv2.resize(img,(round(w*scale),round(h*scale)))
    point=image('pointing_up')
    swipe=image('victory')
    video=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*'MJPG'),25,(640,480))
    assert video.isOpened()
    try:
        for i in range(96):
            frame=np.full((480,640,3),90+i%10,dtype=np.uint8)
            # Keep a textured background even when the hand leaves the view.
            frame[::8,:,:]=145
            if i<30 or 40<=i<85:
                hand=point if i<30 else swipe
                h,w=hand.shape[:2]
                dx=i*2-30 if i<30 else min(76,max(-76,(i-67)*14))
                x=(640-w)//2+dx
                y=(480-h)//2
                frame[y:y+h,x:x+w]=hand
            video.write(frame)
    finally:
        video.release()


def verify_clip(path):
    from air_camera import load_model
    from hand_mouse import AutoHands
    from swipes import pose,dist
    mp,model=load_model()
    video=cv2.VideoCapture(str(path))
    tracker=AutoHands()
    events=[]
    try:
        for i in range(96):
            ok,frame=video.read()
            assert ok
            rgb=cv2.cvtColor(cv2.resize(frame,(480,360),interpolation=cv2.INTER_AREA),cv2.COLOR_BGR2RGB)
            result=model.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB,data=rgb),1000+40*i)
            hands=result.hand_landmarks
            pts=[((1-p.x)*4/3,p.y) for p in hands[0]] if len(hands)==1 else []
            event=tracker.feed(pts,4/3,1+i*.04)
            if event:events.append(event)
            if i in (6,15,25,52,68) and pts:
                scale=dist(pts[0],pts[9])
                print("Hand sample",i,pose(pts,automatic=True),"pinches",dist(pts[4],pts[8])/scale,dist(pts[4],pts[12])/scale, event)
        print("Replay events",events,flush=True)
        assert len(set(e for e in events if e.startswith("MOVE ")))>1
        assert [e for e in events if e.startswith("DO ")]==["DO back"]
        assert not any(e in ("DOWN","RIGHT") for e in events)
    finally:
        video.release()
        model.close()


if __name__=='__main__':
    if os.environ.get('GITHUB_ACTIONS')!='true':
        raise SystemExit('CI only')
    import cv2
    clip=Path(os.environ['RUNNER_TEMP'])/'jarvis-gesture.avi'
    if '--build' in sys.argv:
        make_clip(clip)
        sys.path.insert(0,str(Path(__file__).resolve().parent))
        verify_clip(clip)
    else:
        capture=cv2.VideoCapture
        class Replay:
            def __init__(self,*args):
                self.video=capture(str(clip))
            def isOpened(self):return self.video.isOpened()
            def read(self):
                ok,frame=self.video.read()
                if not ok:
                    self.video.set(cv2.CAP_PROP_POS_FRAMES,0)
                    return self.video.read()
                return ok,frame
            def release(self):self.video.release()
        cv2.VideoCapture=Replay
        runpy.run_path(str(Path(__file__).with_name('air_camera.py')),run_name='__main__')
