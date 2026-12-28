"""Qt worker port of Sagar Tamang's lib/handTracker.ts (MIT).
See SAGAR-ULTRON-LICENSE.txt. This mode never emits OS input.
"""
from math import dist


class OrbHands:
    def __init__(self):
        self.points = {}
        self.last = None

    def update(self, hands):
        states = {}
        grabs = {}
        for name, landmarks in hands:
            if len(landmarks) < 21 or name in states:
                continue
            palm = dist(landmarks[0], landmarks[9])
            if palm < .000001:
                continue
            a,b = landmarks[4], landmarks[8]
            ratio = dist(a,b)/palm
            center = (1-(a[0]+b[0])/2, (a[1]+b[1])/2)
            held, old = self.points.get(name,(False,center))
            held = ratio <= .45 if held else ratio < .32
            point = tuple(prev+.4*(v-prev) for prev,v in zip(old,center))
            states[name] = held,point
            if held:
                grabs[name] = point
        self.points = states
        previous, self.last = self.last, grabs
        if not previous or previous.keys()!=grabs.keys():
            return
        if len(grabs)==1:
            key = next(iter(grabs))
            dx,dy = (x-y for x,y in zip(grabs[key],previous[key]))
            return 'SPIN',dx,dy
        if len(grabs)==2:
            before,after=dist(*previous.values()),dist(*grabs.values())
            if min(before,after)>.03:
                return 'ZOOM',max(.82,min(1.22,after/before))
