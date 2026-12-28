"""Bounded, manually reviewed desktop gestures. No shell or remote command listener."""
import re
import time

KEYS={'play pause':'playpause','volume up':'volumeup','volume down':'volumedown',
      'mute':'volumemute','next track':'nexttrack','previous track':'prevtrack',
      'show desktop':'winleft d','switch window':'alt tab','zoom in':'ctrl +',
      'zoom out':'ctrl -','reset zoom':'ctrl 0','copy':'ctrl c'}


def parse(text):
    steps=[]
    for line in text.strip().splitlines():
        cmd=line.strip().lower()
        if cmd in KEYS:
            steps.append(('hotkey',*KEYS[cmd].split()))
        elif re.fullmatch(r'(click|move) \d{1,5} \d{1,5}',cmd):
            name,x,y=cmd.split()
            steps.append(('moveTo' if name=='move' else 'click',int(x),int(y)))
        elif re.fullmatch(r'scroll -?[1-9][0-9]?',cmd):
            steps.append(('scroll',int(cmd.split()[1])))
        elif re.fullmatch(r'type [ -~]{1,200}',line.strip(),re.I):
            steps.append(('write',line.strip()[5:]))
        else:
            raise ValueError('Unknown action. Try scroll -4, move 400 300, click 400 300, type Hello, switch window or play pause.')
    if not 1<=len(steps)<=12:
        raise ValueError('Enter 1–12 actions, one per line.')
    return steps


def run(steps,stop):
    import pyautogui as gui
    import os
    if os.name=='nt':
        import ctypes
        escape=lambda:ctypes.windll.user32.GetAsyncKeyState(27)&0x8000
    else:
        escape=lambda:False
    for step in steps:
        if step[0] in ('moveTo','click') and not gui.onScreen(*step[1:]):
            raise ValueError('Target outside primary screen.')
    def wait(seconds):
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            if stop.wait(.04) or escape():
                raise ValueError('Pilot stopped.')
            gui.failSafeCheck()
    wait(3)
    for name,*args in steps:
        wait(.45)
        if name=='write':
            for c in args[0]:
                wait(.02)
                gui.write(c,_pause=False)
        else:
            getattr(gui,name)(*args)
    return {'actions issued':len(steps),'check':'Verify the result in the target window.'}
