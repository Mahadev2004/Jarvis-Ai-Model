import unittest
from unittest.mock import Mock
from vision.swipes import Swipe, pose, ACTIONS
from vision.air_actions import shortcut, KEYS


def hand(count, x=.5, y=.6):
    p=[(x,y)]*21
    for j in range(4):
        dx=x+(j-1.5)*.03
        f=5+4*j
        p[f:f+4]=[(dx,y-.12),(dx,y-.17),(dx,y-.20),(dx,y-.25)] if j<count else [
            (dx,y-.12),(dx,y-.15),(dx,y-.12),(dx,y-.08)]
    return p


def run(count,dx,dy,detector=None,t0=0):
    d=detector or Swipe()
    out=[]
    for i,u in enumerate([0,0,0,0,.12,.3,.58,.81,1,1.1]):
        cmd=d.feed(pose(hand(count,.5+u*dx,.6+u*dy)),t0+i*.065)
        if cmd: out.append(cmd)
    return out


class AirTests(unittest.TestCase):
    def test_all_directions(self):
        for n in (2,3,4):
            for direction,dx,dy in [('left',-.25,0),('right',.25,0),('up',0,-.25),('down',0,.25)]:
                with self.subTest(n=n,direction=direction):
                    self.assertEqual(run(n,dx,dy),[ACTIONS[n][direction]])

    def test_no_misfires(self):
        for n in (0,1,2,3,4):
            for dx,dy in [(0,0),(.03,.01),(.22,.22),(-.25,.19)]:
                self.assertEqual(run(n,dx,dy),[])
        self.assertEqual(run(1,.25,0),[])
        self.assertIsNone(pose([(0,0)]*21))
        self.assertIsNone(pose([]))

    def test_rearm(self):
        detector=Swipe()
        self.assertEqual(run(3,0,.25,detector),['screenshot'])
        self.assertEqual(run(3,0,-.25,detector,1.5),[])
        for t in (2.2,2.3,2.4):
            detector.feed(None,t)
        self.assertEqual(run(3,0,-.25,detector,2.5),['screenshot'])

    def test_jump_or_unstable(self):
        d=Swipe()
        for i in range(9):
            self.assertIsNone(d.feed((2+i%3,.4+.04*i,.6,.12),i*.06))
        self.assertIsNone(d.feed((3,.8,.6,.12),1.2))
        self.assertIsNone(d.feed((3,.2,.6,.12),1.3))

    def test_keys(self):
        api=Mock()
        api.GetAsyncKeyState.return_value=0
        for name,keys in KEYS.items():
            api.reset_mock()
            self.assertTrue(shortcut(name,api))
            events=[c.args for c in api.keybd_event.call_args_list]
            self.assertEqual([x[0] for x in events],list(keys+keys[::-1]))
            self.assertTrue(all(x[2]&2 for x in events[len(keys):]))
        api.reset_mock()
        api.GetAsyncKeyState.return_value=0x8000
        self.assertFalse(shortcut('next window',api))
        api.keybd_event.assert_not_called()

    def test_scroll(self):
        api=Mock()
        api.GetAsyncKeyState.return_value=0
        shortcut('scroll up',api)
        shortcut('scroll down',api)
        self.assertEqual([x.args[3] for x in api.mouse_event.call_args_list],[360,-360])

    def test_modifier_cleanup(self):
        api=Mock()
        api.GetAsyncKeyState.return_value=0
        api.keybd_event.side_effect=[None,RuntimeError('unavailable'),None]
        with self.assertRaises(RuntimeError):
            shortcut('next window',api)
        self.assertEqual(api.keybd_event.call_args.args,(0x12,0,2,0))
