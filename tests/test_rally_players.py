"""Synthetic player assignment and shirt sampling tests. No GPU or source files."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from tracking import rally, rally_players as rp, rally_worker as worker


RED = np.array([15., 20., 165.])
BLUE = np.array([175., 25., 20.])
GREEN = np.array([15., 170., 25.])


def setup():
    return dict(start=10., end=16., setup_frame=10., segmentation='experimental',
                corners=[[.3,.6],[.7,.6],[.6,.5],[.4,.5]],
                players=[[.12,.25,.38,.75],[.62,.25,.88,.75]])


def person(x, seated=False, wrist=0.):
    points = np.zeros((13,3))
    points[:,0] = x
    points[:,2] = .95
    points[1:3] = [[x-.05,.35,.9],[x+.05,.35,.9]]
    points[5:7,1] = .45 + wrist
    points[7:9] = [[x-.04,.53,.9],[x+.04,.53,.9]]
    points[9:11,1] = .55 if seated else .64
    points[11:13,1] = .72
    return [x-.08,.25,x+.08,.75,.9,*points.ravel().tolist()]


class PlayerSelectionTests(unittest.TestCase):
    def test_seated_scorer_inside_box_and_player_outside(self):
        cfg = setup()
        people = [[person(.25, True), person(.39), person(.75)]] * 60
        colors = [[RED, RED, BLUE]] * 60
        result = rally.players(cfg, people, colors)
        self.assertTrue(np.allclose(result[:,0,0], .31))
        classic = rally.players(dict(cfg, segmentation='classic'), people, colors)
        self.assertTrue(np.allclose(classic[:,0,0], .17))
        automatic = dict(cfg, players=[])
        np.testing.assert_equal(rally.players(automatic, people, colors),
                                rally.players(dict(automatic, segmentation='classic'), people))

    def test_short_crouch_is_not_a_fixed_seat(self):
        people = [[person(.25, True)]] * 12 + [[person(.25)]] * 48
        self.assertFalse(np.any(rp.seated_people(people)))

    def test_setup_time_and_reacquisition_after_occlusion(self):
        cfg = dict(setup(), setup_frame=12.)
        people = [[person(.25),person(.75)]]*25 + [[]]*8 + [
            [person(.25),person(.29),person(.75)]]
        colors = [[GREEN,BLUE]]*10 + [[RED,BLUE]]*15 + [[]]*8 + [[GREEN,RED,BLUE]]
        self.assertAlmostEqual(rally.players(cfg, people, colors)[-1,0,0], .21)
        self.assertAlmostEqual(rally.players(cfg, people)[-1,0,0], .17)

    def test_learn_only_during_play_with_unambiguous_motion(self):
        moving = [[person(.25, wrist=.06*(i%2)), person(.75)] for i in range(60)]
        for play, extra, expected in [(True, False, True), (False, False, False),
                                      (True, True, False)]:
            with self.subTest(play=play, extra=extra):
                people = [frame + ([person(.32)] if extra else []) for frame in moving]
                colors = [[RED,BLUE]+([GREEN] if extra else [])]*60
                with patch.object(rp.Shirts, 'update') as update:
                    rally.players(setup(), people, colors, np.full(60, play))
                self.assertEqual(any(call.args[0][0] is not None for call in update.call_args_list),
                                 expected)

    def test_similar_shirts_and_long_break(self):
        model = rp.Shirts([RED, RED.copy()])
        self.assertEqual(model.preference(0, RED), 0)
        model = rp.Shirts([RED, BLUE])
        for _ in range(3000):
            model.update([None, None])
        self.assertGreater(model.preference(0, RED), model.preference(0, BLUE))

    def test_hidden_server_requires_an_uninterrupted_exchange_and_space(self):
        exchange = np.zeros(100, dtype=bool)
        exchange[30:55] = True
        obscured_ready = np.zeros_like(exchange)
        obscured_ready[18:27] = True
        def start(lower=0):
            return rally.recover_serve(50, rally.intervals(exchange, 4),
                                       exchange, obscured_ready, lower)
        self.assertEqual(start(), 22)
        self.assertEqual(start(lower=25), 50)
        exchange[38:48] = False
        self.assertEqual(start(), 50)
        exchange[38:48] = True
        obscured_ready[:] = False
        self.assertEqual(start(), 50)

    def test_end_switch_and_replacement_are_confirmed_over_multiple_samples(self):
        model = rp.Shirts([RED, BLUE])
        model.update([BLUE, RED])
        np.testing.assert_equal(model.samples, [RED, BLUE])
        for _ in range(2):
            model.update([BLUE, RED])
        np.testing.assert_equal(model.samples, [BLUE, RED])
        for _ in range(4):
            model.update([GREEN, RED])
        self.assertLess(model.preference(0, BLUE), .32)
        np.testing.assert_allclose(model.samples, [BLUE, RED])
        for _ in range(6):
            model.update([GREEN, RED])
        np.testing.assert_allclose(model.samples, [GREEN, RED])
        # A change at the same time as switching ends can be learned per side.
        for _ in range(12):
            model.update([RED, BLUE])
        np.testing.assert_allclose(model.samples, [RED, BLUE])


class HeightReferenceTests(unittest.TestCase):
    def setUp(self):
        self.people = np.zeros((1500, 2, 44))
        self.people[:, :, 4] = .9
        self.people[:, :, 1] = .30
        self.people[:, :, 3] = [.83, .43]
        self.people[550:950, :, 3] = [.73, .55]
        self.play = np.ones(1500, dtype=bool)
        self.play[400:550] = self.play[950:1100] = False

    def references(self):
        return rp.height_references(self.people, self.play, rally.HZ)

    def test_switch_and_return_use_local_height_even_without_shirt_data(self):
        self.people[400:550, :, 3] = .97  # people passing during a break
        self.people[120:132, 1, 3] = .39  # low server behind the table
        refs = self.references()
        np.testing.assert_allclose(refs[[120,700,1300]], [[.53,.13],[.43,.25],[.53,.13]])
        far = self.people[:, 1]
        self.assertFalse(rally.body(far)[0,125])
        self.assertTrue(rally.body(far, refs[:,1])[0,125])
        flipped = rp.height_references(self.people[:,::-1], self.play, rally.HZ)
        np.testing.assert_allclose(flipped, refs[:,::-1])

    def test_height_is_relative_to_camera_scale_and_confidence_still_matters(self):
        refs = self.references()
        self.people[:, :, 1:4:2] *= .8
        np.testing.assert_allclose(self.references(), .8*refs)
        self.people[30,1,4] = .35
        self.assertFalse(rally.body(self.people[:,1], self.references()[:,1])[0,30])

    def test_quiet_gaps_and_brief_crouches_do_not_change_scale(self):
        self.people[550:950, :, 3] = [.83, .43]
        self.people[550:562, :, 3] = [.73, .55]
        self.assertIsNone(self.references())
        self.people[550:950, :, 3] = [.65, .39]  # both ends shrink
        self.assertIsNone(self.references())

    def test_no_change_without_sustained_paired_evidence(self):
        self.play[:] = True
        self.assertIsNone(self.references())
        self.people[400:1100,1,4] = 0
        self.people[610:690,1,4] = .9
        self.assertIsNone(self.references())
        self.play[:] = False
        self.assertIsNone(self.references())

    def test_keep_only_overlapping_preparation_and_respect_previous_end(self):
        events = [dict(start=12., serve=12.4, finish=14., end=14.3),
                  dict(start=14.5, serve=15., finish=16., end=16.3),
                  dict(start=18., serve=18.4, finish=20., end=20.3)]
        baseline = [dict(start=11.3, serve=11.7, finish=13.),
                    dict(start=14.1, serve=14.5, finish=16.),
                    dict(start=17., serve=17.4, finish=18.2)]
        rally.preserve_serve_prep(events, baseline, 11.5)
        self.assertEqual([c['start'] for c in events], [11.5,14.3,18.])
        self.assertEqual([c['serve'] for c in events], [12.4,15.,18.4])


class ShirtCacheTests(unittest.TestCase):
    def test_torso_avoids_background_and_rejects_unreliable_joints(self):
        image = np.zeros((200,300,3), dtype=np.uint8)
        image[70:105,60:90] = RED
        hidden = person(.75)
        hidden[5+7*3+2] = 0
        self.assertEqual(worker.shirt_samples(image,[person(.25),hidden]), [RED.tolist(),None])
        self.assertEqual(worker.shirt_samples(image,[]), [])

    def test_upgrade_pose_cache_once_and_keep_missing_frames_aligned(self):
        cfg = dict(setup(), end=10.3)
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            pose = folder/'pose-0000.json'
            pose.write_text(json.dumps([[person(.25)],[]]))
            images = [np.full((100,200,3), RED, dtype=np.uint8)]*2
            with patch.object(worker,'frames',return_value=iter(images)) as frames, \
                 patch.object(worker,'load_pose') as load, patch.object(worker,'progress'):
                worker.extract_pose(dict(cfg, segmentation='classic'),folder)
                worker.extract_pose(dict(cfg, players=[]),folder)
                frames.assert_not_called()
                worker.extract_pose(cfg,folder)
                worker.extract_pose(cfg,folder)
                frames.assert_called_once()
                load.assert_not_called()
            self.assertEqual(rp.read_shirts(cfg,folder), [[RED.tolist()],[],[]])
