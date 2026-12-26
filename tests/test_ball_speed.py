"""Synthetic ground truth for planar motion. Run without model weights or GPU."""
from pathlib import Path
import io
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from backend import ball, ball_speed


# 100 pixels/metre on the long side, with the short side foreshortened.
TABLE = [[.3, .55], [.574, .55], [.574, .45], [.3, .45]]


def run(start, metres_per_second, group=1, fps=50):
    return [[start+i/fps, .2+i*metres_per_second*.1/fps, .5, .8, group]
            for i in range(10)]


def track(points, cuts=(), fps=50):
    return dict(points=points, start=0, end=1, size=(1000, 600), frames=fps, cuts=cuts)


def style(*starts, hidden=()):
    return dict(speed=True, hidden=hidden, calibrations=[
        dict(start=t, corners=TABLE) for t in starts])


class SpeedTests(unittest.TestCase):
    def test_scale_and_invalid_corners(self):
        self.assertAlmostEqual(ball_speed.pixels_per_metre(TABLE, (1000,600)), 100)
        for invalid in [TABLE[:3], TABLE[:2]+TABLE[3:]+TABLE[2:3],
                        [[0,0]]*4, [[-1,0]]+TABLE[1:]]:
            with self.assertRaises(ValueError):
                ball_speed.pixels_per_metre(invalid, (1000,600))

    def test_source_time_and_single_record(self):
        for fps in (30, 50, 59.94, 120):
            points = run(0, 10, fps=fps)+run(.4, 5, 2, fps)+run(.7, 12, 3, fps)
            rows = ball_speed.timeline(track(points, fps=fps), style(0))
            self.assertEqual([r[1:] for r in rows], [
                [None,None], [36,36], [None,36], [18,36], [None,36],
                [43,43], [None,43]])
            self.assertEqual(sorted(r[0] for r in rows), [r[0] for r in rows])

    def test_scene_requires_calibration_and_preserves_record(self):
        data = track(run(0,10)+run(.2,6), [.2])
        rows = ball_speed.timeline(data, style(0))
        self.assertEqual(rows[-1], [.2, None, 36])
        rows = ball_speed.timeline(data, style(0,.2))
        self.assertEqual(rows[-2][1:], [22,36])
        self.assertEqual(ball_speed.timeline(data, {}), [[0,None,None]])

    def test_exclusions_and_missing_detections(self):
        points = run(0, 10)+run(.4, 35, 2)
        points[5][3] = 0
        rows = ball_speed.timeline(track(points), style(0, hidden=[(.4, .9)]))
        self.assertEqual(rows[2], [.1,None,36])
        self.assertEqual(rows[-1][2], 36)
        rows = ball_speed.timeline(track(run(0,10)), style(0, hidden=[(.085,.095)]))
        self.assertEqual(rows[2], [.085,None,36])
        self.assertGreaterEqual(rows[3][0], .16)

    def test_jump_and_group_change_do_not_create_records(self):
        points = run(0, 5)
        points[5][1] = .91
        rows = ball_speed.timeline(track(points), style(0))
        self.assertEqual(rows[-1][2], 18)
        rows = ball_speed.timeline(track(run(0,5)[:3]+run(.06,20,2)[:3]), style(0))
        self.assertEqual(rows, [[0,None,None]])

    def test_overlay_speed_only_trim_and_replay(self):
        data = track(run(0,10)+run(.4,5,2))
        trail = dict(style(0), key='k', color='#d6ff4d', opacity=90, width=7, ms=180)
        clip = SimpleNamespace(start=.4, end=.8, trail=trail, trail_span=(0,1))
        for factor in (1, 2):
            stream = io.StringIO()
            path = Path('unused.ass')
            with patch.object(ball, 'load', return_value=data), patch.object(
                    Path, 'open', return_value=stream), patch.object(stream, 'close'):
                peak = ball.write_overlay(path, None, clip, 1920,1080,None,factor,50,False)
                text = stream.getvalue()
            self.assertIn('CURRENT SPEED', text)
            self.assertIn('FASTEST SPEED', text)
            self.assertIn('≈18', text)
            self.assertIn('≈36', text)
            self.assertNotIn(r'\fad', text)
            self.assertIn(ball._clock(.06*factor), text)
            self.assertEqual(peak,36)
        clip.speed_peak = 72
        out = io.StringIO()
        best = ball._write_speed(out, ball_speed.timeline(data,trail), clip, 1920,1080,
                                 lambda t:t-clip.start, 1)
        self.assertEqual(best,72)
        self.assertIn('≈72', out.getvalue())
        self.assertNotIn('≈36', out.getvalue())
