"""JARVIS adaptation of Mahadev2004/Hand-Gesture-Control-. Mirrored camera coordinates."""
from math import dist,isfinite

if __package__:from .swipes import Swipe,pose
else:from swipes import Swipe,pose

MOUSE_SWIPES={'back':'previous tab','forward':'next tab','desktop left':'previous window',
              'desktop right':'next window','task view':'maximize','show desktop':'minimize'}


class HandMouse:
    def __init__(self):
        self.stroke=Swipe()
        self.reset()

    def reset(self):
        self.pos=None
        self.held=None
        self.candidate=None
        self.last=None

    def feed(self,points,aspect,now):
        if self.last is not None and now-self.last>.25:self.reset()
        self.last=now
        sample=pose(points)
        if len(points)!=21 or not .054<=dist(points[0],points[9])<=.48:
            self.reset()
            self.stroke.feed(None,now)
            return 'RELEASE'
        scale=dist(points[0],points[9])
        index=dist(points[4],points[8])/scale
        middle=dist(points[4],points[12])/scale
        if self.held:
            self.stroke.feed(None,now)
            if (index if self.held=='left' else middle)>.44:
                self.reset()
                return 'RELEASE'
            if self.held=='right':return None
        elif min(index,middle)<.28:
            self.stroke.feed(None,now)
            if self.pos is None or abs(index-middle)<.10:
                self.candidate=None
                return None
            key='left' if index<middle else 'right'
            if key!=self.candidate:
                self.candidate=key
                return None
            self.held=key
            self.anchor=points[8]
            self.origin=self.pos
            return 'DOWN' if key=='left' else 'RIGHT'
        elif sample:
            self.reset()
            action=self.stroke.feed(sample,now)
            if action:return 'DO '+MOUSE_SWIPES.get(action,action)
            return None
        else:
            self.stroke.feed(None,now)
            self.candidate=None
            if dist(points[8],points[0])<dist(points[6],points[0])+.18*scale:
                self.reset()
                return None
        if self.held:
            # Relative movement prevents the cursor jumping as the pinch closes.
            target=(self.origin[0]+(points[8][0]-self.anchor[0])/aspect,
                    self.origin[1]+points[8][1]-self.anchor[1])
        else:target=(points[8][0]/aspect,points[8][1])
        target=tuple(max(0,min(1,v)) for v in target)
        self.pos=tuple(p+(v-p)/5 for p,v in zip(self.pos or target,target))
        return 'MOVE %.6f %.6f'%self.pos


class Pointer:
    def __init__(self,api):
        self.api=api
        self.down=False
        self.armed=False

    def release(self):
        self.armed=False
        if self.down:
            self.api.mouse_event(4,0,0,0,0)
            self.down=False

    def apply(self,msg):
        if msg=='RELEASE':
            self.release()
            return
        if msg.startswith('MOVE '):
            x,y=map(float,msg.split()[1:])
            if not all(isfinite(v) and 0<=v<=1 for v in (x,y)):
                self.release()
                return
            self.api.SetCursorPos((round(x*(self.api.GetSystemMetrics(0)-1)),
                                   round(y*(self.api.GetSystemMetrics(1)-1))))
            self.armed=True
        elif self.armed and not self.down:
            self.armed=False
            if msg=='DOWN':
                self.api.mouse_event(2,0,0,0,0)
                self.down=True
            elif msg=='RIGHT':
                try:self.api.mouse_event(8,0,0,0,0)
                finally:self.api.mouse_event(16,0,0,0,0)
