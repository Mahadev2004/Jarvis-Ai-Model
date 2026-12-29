"""Landmarks are in mirrored, aspect-corrected image coordinates. No camera I/O."""
from math import hypot

ACTIONS = {
    2: dict(left="back", right="forward", up="scroll up", down="scroll down"),
    3: dict(left="previous window", right="next window", up="screenshot", down="screenshot"),
    4: dict(left="desktop left", right="desktop right", up="task view", down="show desktop"),
}


def dist(a, b):
    return hypot(a[0]-b[0], a[1]-b[1])


def pose(points,automatic=False):
    """Require adjacent extended fingers starting at index. Ignore thumb position."""
    if len(points) != 21:
        return None
    wrist = points[0]
    scale = dist(wrist, points[9])
    if not .054 <= scale <= .48:
        return None
    pattern = []
    for i in (5, 9, 13, 17):
        base, pip, dip, tip = points[i:i+4]
        length = dist(base,pip) + dist(pip,dip) + dist(dip,tip)
        straight = dist(base,tip) > .87*length
        pattern.append(straight and dist(tip,wrist) > dist(pip,wrist)+.18*scale)
    count = sum(pattern)
    if automatic and pattern==[True,False,False,True]:
        count='shortcuts'
    elif (count not in ACTIONS and not (automatic and count==1)) or pattern != [True]*count + [False]*(4-count):
        return None
    center = tuple(sum(points[j][i] for j in (0,5,9,13,17))/5 for i in (0,1))
    return count, *center, scale


class Swipe:
    """One pose, a short stable hold, then one stroke. No repeat until neutral."""
    def __init__(self,actions=ACTIONS):
        self.actions=actions
        self.locked = False
        self.last = -10
        self.absent = None
        self.anchor = None
        self.cooldown = 0

    def feed(self, sample, now):
        gap = now-self.last
        self.last = now
        if gap > .24 or gap < 0:
            self.anchor = None
        if not sample:
            if self.absent is None:
                self.absent = now
            if now-self.absent >= .16:
                self.locked = False
                self.anchor = None
            return
        self.absent = None
        if self.locked or now < self.cooldown:
            return
        fingers,x,y,size = sample
        if not self.anchor or self.anchor[0] != fingers:
            self.anchor = (fingers,x,y,size,now)
            self.armed = None
            return
        _,x0,y0,size0,start = self.anchor
        dx,dy = x-x0,y-y0
        if not .65 < size/size0 < 1.55:
            self.anchor = None
            return
        if self.armed is None:
            if hypot(dx,dy) > .046:
                self.anchor = None
            elif now-start >= .14:
                self.armed = (now,x,y)
            return
        stamp,px,py = self.armed
        if hypot(x-px,y-py) > .19:
            self.anchor = None
            return
        distance = max(abs(dx),abs(dy))
        if distance < .032:
            self.armed = (now,x,y)
            return
        if now-stamp > .75:
            self.anchor = None
            return
        if distance < max(.137,min(.22,size0*1.15)):
            self.armed = (stamp,x,y)
            return
        self.anchor = None
        if min(abs(dx),abs(dy)) > .45*distance or now-stamp < .075:
            return
        self.locked = True
        self.cooldown = now+.65
        if abs(dx)>abs(dy):
            direction = 'left' if dx<0 else 'right'
        else:
            direction = 'up' if dy<0 else 'down'
        return self.actions[fingers][direction]
