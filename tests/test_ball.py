"""Run with python -m unittest discover -s tests. No torch, GPU or video required."""
from pathlib import Path
import json
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from backend import ball
from tracking.trajectory import link


def seq(coords):
    return [(i/60, [] if x is None else [(x, 100., .71)]) for i,x in enumerate(coords)]


class TrajectoryTests(unittest.TestCase):
    def test_bridges_only_short_consistent_gaps(self):
        pts = link(seq([20,25,30,35,None,None,50,55,60,65]))
        self.assertEqual(len(pts), 10)
        self.assertEqual([v[3] for v in pts[4:6]], [0,0])
        self.assertEqual(len(set(v[4] for v in pts)), 1)

    def test_breaks_at_occlusion_or_other_table(self):
        for gap in ([None]*3, [], [None]):
            pts = link(seq([20,25,30,35,40] + gap + [300,304,308,312,316]))
            self.assertEqual(len(set(v[4] for v in pts)), 2)
            self.assertTrue(all(v[3] for v in pts))

    def test_no_stationary_artifact(self):
        self.assertFalse(link(seq([55]*25)))
        self.assertFalse(link([]))

    def test_cut_resets_motion_even_when_points_line_up(self):
        pts = link(seq(range(20, 80, 5)), cuts=[round(5/60,6)])
        self.assertEqual([p[4] for p in pts], [1]*5 + [2]*7)

    def test_table_prefers_main_game(self):
        samples = [(i/50, [(80+i*3, 40, .76),(200+i*4, 145, .66)]) for i in range(18)]
        pts = link(samples, [.3,.45,.7,.72])
        self.assertEqual(len(pts), 18)
        self.assertTrue(all(v[2] > .45 for v in pts))

    def test_over_thirty_seconds(self):
        pts = link(seq([100+abs(30-i%60)*2 for i in range(2700)]))
        self.assertGreater(pts[-1][0], 44)


class OverlayTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.cache = Path(root.name)
        mock = patch.object(ball, 'CACHE', self.cache)
        mock.start()
        self.addCleanup(mock.stop)
        self.src = self.cache / 'test.mp4'
        self.src.write_bytes(b'test')
        self.key = ball.key_for(self.src, 10, 11, 'full')
        self.style = dict(key=self.key, color='#ffdc48', width=4, opacity=90, ms=150)
        self.clip = SimpleNamespace(start=10., end=11., trail=self.style, trail_span=None)
        self.points = [[10+i/59.94,.25+.05*i,.5,.7,int(i>=4)] for i in range(8)]
        ball.file_for(self.key).write_text(json.dumps(dict(
            mode='full', size=[1920,1080], points=self.points)), encoding='utf8')

    def test_detector_cache_isolation_and_legacy_projects(self):
        self.assertEqual(self.key, ball.key_for(self.src,10,11,'full',detector='balltrack'))
        self.assertEqual(ball.load(self.key,self.src,10,11)['mode'], 'full')
        keys = [self.key]
        for detector in ('tracknetv3','blurball'):
            key = ball.key_for(self.src,10,11,'full',detector=detector)
            self.assertNotIn(key, keys)
            keys.append(key)
            ball.file_for(key).write_text(json.dumps(dict(mode='full',detector=detector)))
            self.assertEqual(ball.load(key,self.src,10,11)['detector'],detector)
        with self.assertRaises(ValueError):
            ball.key_for(self.src,10,11,'full',detector='unsupported')

    def test_cache_bound_to_file_range_and_mode(self):
        self.assertNotEqual(self.key, ball.key_for(self.src, 10,11,'auto'))
        self.assertNotEqual(self.key, ball.key_for(self.src, 10,11,'manual',[0,0,.5,1]))
        with self.assertRaises(ValueError):
            ball.load(self.key, self.src, 10, 12)
        self.src.write_bytes(b'different')
        with self.assertRaises(ValueError):
            ball.load(self.key, self.src, 10, 11)
        with self.assertRaises(ValueError):
            ball.file_for('../other')

    def test_rally_cache_requires_matching_area_and_table(self):
        area = (0., .1, 1., .9)
        corners = [(0.3,0.4), (0.7,0.4), (0.7,0.6), (0.3,0.6)]
        key = ball.key_for(self.src,10,11,'rally',area,'balltrack',corners)
        self.assertNotEqual(key, ball.key_for(self.src,10,11,'manual',area))
        self.assertNotEqual(key, ball.key_for(self.src,10,11,'rally',area,'balltrack',
                                               [(0.2,0.4),*corners[1:]]))
        self.assertNotEqual(key, ball.key_for(self.src,10,11,'rally',(0.,0.,1.,1.),'balltrack',corners))
        ball.file_for(key).write_text(json.dumps(dict(
            mode='rally', detector='balltrack', region=area, corners=corners)), encoding='utf8')
        self.assertEqual(ball.load(key,self.src,10,11)['detector'], 'balltrack')

    def test_interrupted_batch_reuses_completed_ranges_in_edit_order(self):
        area = (0., .1, 1., .9)
        corners = [(0.3,0.4), (0.7,0.4), (0.7,0.6), (0.3,0.6)]
        (self.cache/'models').mkdir()
        (self.cache/'models'/'balltrack_best.pth').touch()
        job = SimpleNamespace(video_path=self.src)
        submitted = []

        def worker(job, args, update, saved):
            folder = Path(args[3])
            batch = json.loads((folder/'ranges.json').read_text())
            self.assertEqual(batch['corners'], [list(p) for p in corners])
            submitted.append(batch['ranges'])
            (folder/'0.json').write_text(json.dumps(dict(points=self.points)))
            saved(0)
            if len(submitted) == 1:
                raise RuntimeError('Tracking cancelled')

        with patch.object(ball,'PYTHON',self.src), patch.object(ball,'STORE',self.cache), \
             patch.object(ball,'_worker',side_effect=worker):
            with self.assertRaisesRegex(RuntimeError,'cancelled'):
                ball.track_ranges(job, [(10,11),(4,5)], area, corners, None)
            keys = ball.track_ranges(job, [(4,5),(10,11),(4,5)], area, corners, None)
        self.assertEqual(submitted, [[[10,11],[4,5]],[[4,5]]])
        self.assertEqual(keys[0],keys[2])
        self.assertNotEqual(keys[0],keys[1])
        self.assertEqual(ball.load(keys[1],self.src,10,11)['mode'],'rally')

    def lines(self, factor):
        path = self.cache / 'overlay.ass'
        ball.write_overlay(path, self.src, self.clip, 1280,720,None,factor,59.94)
        return [s for s in path.read_text().splitlines() if s.startswith('Dialogue:')]

    def test_fade_and_frame_alignment(self):
        normal = self.lines(1)
        self.assertEqual(len(normal), 6)
        self.assertIn('0:00:00.01,',normal[0])
        self.assertIn(r'\fad(0,150)', normal[0])
        slow = self.lines(2)
        self.assertIn('0:00:00.03,',slow[0])
        self.assertIn(r'\fad(0,300)', slow[0])

    def test_manual_exclusion(self):
        self.style['hidden'] = [[10,10.06]]
        self.assertEqual(len(self.lines(1)),3)

    def test_soft_lime_has_no_border_even_with_legacy_outline(self):
        self.style.update(color='#d6ff4d', width=7, opacity=90, ms=180,
                          hidden=[[10,10.06]])
        lines = self.lines(2)
        self.assertEqual(len(lines), 3)
        header = (self.cache / 'overlay.ass').read_text()
        self.assertIn('&H194dffd6', header)
        self.assertNotIn('Style: Edge', header)
        style = next(row for row in header.splitlines() if row.startswith('Style: Trail'))
        self.assertEqual(style.split(',')[16:18], ['0', '0'])  # outline and shadow
        for line in lines:
            self.assertIn(',Trail,', line)
            self.assertIn(r'\fad(0,360)', line)
        for old_flag in (True, False):
            self.style['outline'] = old_flag
            self.assertEqual(self.lines(2), lines)
            self.assertEqual((self.cache / 'overlay.ass').read_text(), header)

    def test_trimmed_source_resets_tail_and_checks_full_span(self):
        self.clip.start = self.points[2][0]
        self.clip.end = self.points[7][0]
        with self.assertRaises(ValueError):
            self.lines(1)  # event tracks still require the exact event
        self.clip.trail_span = (10., 11.)
        lines = self.lines(1)
        self.assertEqual(len(lines), 3)
        self.assertIn('0:00:00.01,', lines[0])
        self.clip.trail_span = (10., 12.)
        with self.assertRaises(ValueError):
            self.lines(1)

    def test_stop_fade_before_cut_and_hidden_interval(self):
        cache = ball.file_for(self.key)
        data = json.loads(cache.read_text())
        data['cuts'] = [self.points[4][0]]
        cache.write_text(json.dumps(data))
        self.assertIn(',0:00:00.06,Trail', self.lines(1)[0])
        self.assertIn(',0:00:00.13,Trail', self.lines(2)[0])
        self.style['hidden'] = [[10.05,10.07]]
        self.assertIn(',0:00:00.05,Trail', self.lines(1)[0])


if __name__ == '__main__':
    unittest.main()
