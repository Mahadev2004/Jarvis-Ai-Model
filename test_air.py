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


class HandMouseTests(unittest.TestCase):
    def setUp(self):
        from vision.hand_mouse import HandMouse,Pointer
        self.mouse=HandMouse()
        self.api=Mock()
        self.api.GetSystemMetrics.side_effect=[1001,801]*40
        self.pointer=Pointer(self.api)
        self.now=0

    def frame(self,points):
        self.now+=.04
        msg=self.mouse.feed(points,1,self.now)
        if msg:self.pointer.apply(msg)
        return msg

    def test_cursor_and_drag(self):
        self.frame(hand(1))
        self.assertEqual(self.api.SetCursorPos.call_args.args,((455,280),))
        points=hand(1,.6)
        self.frame(points)
        self.assertEqual(self.api.SetCursorPos.call_args.args,((475,280),))
        points[4]=points[8]
        self.assertIsNone(self.frame(points))
        self.assertEqual(self.frame(points),'DOWN')
        points[4]=points[8]=(.72,.36)
        self.assertTrue(self.frame(points).startswith('MOVE'))
        self.assertTrue(self.pointer.down)
        self.assertEqual(self.frame(hand(1)),'RELEASE')
        self.assertEqual([call.args[0] for call in self.api.mouse_event.call_args_list],[2,4])

    def test_right_once_per_pinch(self):
        self.frame(hand(1))
        points=hand(1)
        points[4]=points[12]
        for _ in range(24):self.frame(points)
        self.assertEqual([call.args[0] for call in self.api.mouse_event.call_args_list],[8,16])

    def test_tracking_loss_and_rearm(self):
        points=hand(1)
        self.frame(points)
        points[4]=points[8]
        self.frame(points)
        self.frame(points)
        self.assertTrue(self.pointer.down)
        self.frame([])
        self.frame(points)
        self.frame(points)
        self.assertFalse(self.pointer.down)
        self.pointer.release()
        self.assertEqual(self.api.mouse_event.call_count,2)

    def test_shortcuts(self):
        from vision.hand_mouse import HandMouse
        for count,dx,dy,action in [(4,.25,0,'next window'),(4,-.25,0,'previous window'),
                    (2,.25,0,'next tab'),(2,-.25,0,'previous tab'),(2,0,-.25,'scroll up'),
                    (4,0,-.25,'maximize'),(4,0,.25,'minimize')]:
            self.mouse=HandMouse()
            events=[]
            for u in [0,0,0,0,0,.12,.30,.58,.81,1]:
                msg=self.frame(hand(count,.5+dx*u,.6+dy*u))
                if msg:events.append(msg)
            self.assertEqual(events,['DO '+action])
        self.api.mouse_event.assert_not_called()

    def test_no_unarmed_click_or_invalid_movement(self):
        for msg in ['DOWN','RIGHT','MOVE nan 1','MOVE -1 0','DOWN']:
            self.pointer.apply(msg)
        self.api.mouse_event.assert_not_called()
        self.api.SetCursorPos.assert_not_called()


class AutomaticGestureTests(unittest.TestCase):
    def setUp(self):
        from vision.hand_mouse import AutoHands
        self.auto=AutoHands()
        self.now=0

    def frame(self,points):
        self.now+=.04
        return self.auto.feed(points,1,self.now)

    def point(self):
        for _ in range(6):event=self.frame(hand(1))
        self.assertTrue(event.startswith('MOVE '))

    def stroke(self,count,dx,dy):
        events=[]
        for u in [0,0,0,0,0,.12,.30,.58,.81,1]:
            points=hand(count,.5+dx*u,.6+dy*u)
            if count==5:points[9:17]=hand(0,.5+dx*u,.6+dy*u)[9:17]
            event=self.frame(points)
            if event:events.append(event)
        return events

    def test_switch_both_ways(self):
        self.point()
        self.assertEqual(self.stroke(2,.24,0),['RELEASE','DO forward'])
        self.assertIsNone(self.frame(hand(1)))
        self.point()
        self.now+=.7
        self.point()
        self.assertEqual(self.stroke(4,-.24,0),['RELEASE','DO desktop left'])

    def test_automatic_actions(self):
        for count,mapping in {**ACTIONS,5:dict(left='previous tab',right='next tab',up='maximize',down='minimize')}.items():
            for direction,dx,dy in [('left',-.25,0),('right',.25,0),('up',0,-.25),('down',0,.25)]:
                self.setUp()
                self.assertEqual(self.stroke(count,dx,dy),['DO '+mapping[direction]])

    def test_drag_owns_motion(self):
        self.point()
        pts=hand(1)
        pts[4]=pts[8]
        self.assertIsNone(self.frame(pts))
        self.assertEqual(self.frame(pts),'DOWN')
        for i in range(15):
            pts=hand(4,.5+i*.02)
            pts[4]=pts[8]
            self.assertTrue(self.frame(pts).startswith('MOVE '))
        self.assertEqual(self.frame(hand(4)),'RELEASE')
        self.assertIsNone(self.frame(hand(1)))

    def test_right_and_loss(self):
        self.point()
        pts=hand(1)
        pts[4]=pts[12]
        self.assertEqual([self.frame(pts) for _ in range(4)],[None,'RIGHT',None,None])
        self.assertEqual(self.frame([]),'RELEASE')
        self.assertIsNone(self.frame(pts))
        self.point()
        pts[4]=pts[8]
        self.frame(pts)
        self.assertEqual(self.frame(pts),'DOWN')
        self.now+=.3
        self.assertEqual(self.frame(pts),'RELEASE')

    def test_pointing_with_thumb_resting_on_folded_finger(self):
        pts=hand(1)
        pts[4]=pts[12]
        events=[self.frame(pts) for _ in range(12)]
        self.assertTrue(events[-1].startswith("MOVE "))
        self.assertNotIn("RIGHT",events)
        self.frame(hand(1))
        self.frame(pts)
        self.assertEqual(self.frame(pts),"RIGHT")

    def test_brief_and_ambiguous_poses(self):
        for n in [0,1,1,0,1,2,3,1,1,1,0]:self.assertIsNone(self.frame(hand(n)))
        self.point()
        self.assertEqual(self.frame(hand(2)),'RELEASE')
        pts=hand(1)
        pts[4]=pts[8]
        for _ in range(5):self.assertIsNone(self.frame(pts))


class Sample:
    size=100
    def __init__(self,value):self.value=value
    def __getitem__(self,key):return self
    def max(self):return self.value
    def std(self):return self.value/2
    def tobytes(self):return bytes([self.value])


class CameraTests(unittest.TestCase):
    def test_camera_with_no_frames_is_released(self):
        from vision.air_camera import open_camera
        cv = Mock()
        dead, live = Mock(), Mock()
        dead.isOpened.return_value = False
        frame=Sample(90)
        live.read.side_effect=[(True,Sample(0)),(True,Sample(91)),(True,frame)]
        cv.VideoCapture.side_effect = [dead, live]
        self.assertEqual(open_camera(cv,4), (live, frame))
        self.assertEqual(cv.VideoCapture.call_args_list[0].args[0],4)
        self.assertEqual(live.read.call_count,3)
        dead.release.assert_called_once()
        live.release.assert_not_called()

    def test_no_camera(self):
        from vision.air_camera import open_camera
        cv = Mock()
        cv.VideoCapture.return_value.isOpened.return_value = False
        with self.assertRaises(OSError):
            open_camera(cv)
        self.assertEqual(cv.VideoCapture.call_count, cv.VideoCapture.return_value.release.call_count)

    def test_reject_blank_and_frozen(self):
        from unittest.mock import patch
        from vision.air_camera import open_camera
        cv=Mock()
        cv.error=RuntimeError
        frame=Sample(90)
        with patch("vision.air_camera.time.monotonic",side_effect=range(200)), patch("vision.air_camera.time.sleep"):
            for sample in (Sample(0),frame):
                cv.VideoCapture.return_value.read.return_value=(True,sample)
                with self.assertRaisesRegex(OSError,"BlankFeed"):
                    open_camera(cv)
