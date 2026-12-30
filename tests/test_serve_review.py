"""CPU-only checks for service turns and the Auto Rally worker."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from tracking import rally, rally_worker, serve_review as sr


def fixture():
    cfg = dict(start=200., corners=[[.3,.6], [.7,.6], [.7,.4], [.3,.4]])
    cuts = [dict(start=200.+s, end=203.+s) for s in (0, 4, 8)]
    balls = [[] for _ in range(130)]
    people = np.zeros((130,2,44))
    people[:,0,:5] = [.2,.25,.38,.8,.9]
    people[:,1,:5] = [.58,.3,.74,.6,.9]
    joints = people[:,:,5:].reshape(130,2,13,3)
    joints[:,:,1:3,:] = [.5,.4,.9]
    joints[:,1,5,:] = [.62,.45,.9]

    def stroke(start, direction):
        for i, x in enumerate(np.linspace(-.13,.13,7)):
            balls[start+i] = [[.5+direction*x,.45,.7]]

    for j in (10, 50, 90):
        stroke(j, -1)
    stroke(17, 1)
    return cfg, cuts, balls, people


class HandoffTests(unittest.TestCase):
    def setUp(self):
        self.cfg, self.cuts, self.balls, self.people = fixture()
        self.cfg.update(segmentation='experimental', players=[[.2,.25,.38,.8],[.58,.3,.74,.6]])
        self.balls[10:24] = [[] for _ in range(14)]
        for j, x in enumerate(np.linspace(.37, .63, 7)):
            self.balls[10+j] = [[x,.45,.7]]  # Pass towards the right wrist.
            self.balls[57+j] = [[x,.45,.7]]  # Return of the next real serve.
        self.people[19:36,0,1] = .38  # The passer settles into receive.

    def detect(self):
        with (patch.object(rally, 'observations', return_value=(None, self.balls, self.people)),
              patch.object(rally, 'segment', side_effect=lambda *_: deepcopy(self.cuts)),
              patch.object(rally_worker, 'progress')):
            return rally_worker.find_events(self.cfg, None)

    def test_handoff_removed_before_counting_attempts_and_offline_review_is_lossless(self):
        old = sr.review(self.cfg, self.cuts, self.balls, self.people)
        self.assertEqual([r['serving_side'] for r in old], ['left', 'right', 'right'])
        events = self.detect()
        self.assertEqual([e['start'] for e in events], [204.,208.])
        self.assertEqual([e['serve_review']['rally_id'] for e in events], [1,2])
        self.assertEqual([e['serve_review']['serve_number'] for e in events], [1,2])
        self.people = self.people[:,::-1]
        self.assertEqual(self.detect(), events)
        self.cfg['players'] = []
        self.assertEqual(len(self.detect()), 3)

    def test_handoff_from_the_right_in_a_mirrored_view(self):
        self.people[:, :, [0, 2]] = 1 - self.people[:, :, [2, 0]]
        self.people[:, :, 5::3] = 1 - self.people[:, :, 5::3]
        for frame in self.balls:
            for point in frame:
                point[0] = 1 - point[0]
        events = self.detect()
        self.assertEqual([e['start'] for e in events], [204., 208.])
        self.assertEqual(events[0]['serve_review']['serving_side'], 'left')

    def test_walk_back_can_confirm_a_pass_without_a_visible_catch(self):
        self.people[:,1,5+5*3+2] = 0
        self.assertEqual(len(self.detect()), 3)
        self.people[16:22,0,0:3:2] += .1
        self.assertEqual(len(self.detect()), 2)

    def test_keep_a_short_serve_with_toss_or_return(self):
        self.balls[6] = [[.37,.27,.8]]
        self.assertEqual(len(self.detect()), 3)
        self.balls[6] = []
        self.balls[17:24] = deepcopy(self.balls[50:57])
        self.assertEqual(len(self.detect()), 3)

    def test_delayed_serve_requires_catch_while_walking_away(self):
        self.cuts.pop()
        self.cuts[0]['reason'] = 'flight'
        self.cuts[1].update(start=208., end=211.)
        self.balls[90:104] = self.balls[50:64]
        self.balls[50:64] = [[] for _ in range(14)]
        for i, x in enumerate(np.linspace(.37, .63, 9)):
            self.balls[10+i] = [[x,.45,.7]]
        self.people[70:85,0,1] = .38
        self.assertEqual(len(self.detect()), 2)
        self.people[10:19,1,0:3:2] -= np.linspace(.1, 0, 9)[:,None]
        self.assertEqual([e['start'] for e in self.detect()], [208.])
        self.people[13,1,4] = 0
        self.assertEqual(len(self.detect()), 2)
        self.people[13,1,4] = .9
        self.people[:,1,5+5*3+2] = 0
        self.assertEqual(len(self.detect()), 2)

    def test_missing_or_inconclusive_evidence_preserves_the_point(self):
        self.people[19:36,0,1] = .25
        self.assertEqual(len(self.detect()), 3)
        self.people[19:36,0,1] = .38
        self.people[10:15,1,4] = 0
        self.assertEqual(len(self.detect()), 3)
        self.people[10:15,1,4] = .9
        self.balls[57:64] = [[] for _ in range(7)]
        self.assertEqual(len(self.detect()), 3)


class ServeReviewTests(unittest.TestCase):
    def test_worker_scores_the_original_sequence_before_any_filtering(self):
        cfg, cuts, balls, people = fixture()
        with (patch.object(rally, 'observations', return_value=(None, balls, people)),
              patch.object(rally, 'segment', side_effect=lambda *_: deepcopy(cuts)),
              patch.object(rally_worker, 'progress')):
            self.assertEqual(rally_worker.find_events(dict(cfg, segmentation='classic'), None), cuts)
            events = rally_worker.find_events(dict(cfg, segmentation='experimental'), None)
        self.assertEqual([c['serve_review']['review'] for c in events], ['possible_let','none','none'])
        self.assertEqual([c['serve_review']['serve_number'] for c in events], [1,2,3])

    def test_test_project_includes_next_serve_and_never_replaces_edits(self):
        cfg, cuts, balls, people = fixture()
        cfg['video'] = 'source.mp4'
        cuts[0]['brightness'] = 45
        rows = sr.review(cfg, cuts, balls, people)
        clips = list(sr.review_clips(cfg, cuts, rows))
        self.assertEqual(len(clips), 1)
        self.assertEqual(clips[0]['start'], cfg['start'])
        self.assertTrue(rows[1]['first_flight_s'] < clips[0]['end'] <= cuts[1]['end'])
        self.assertEqual(clips[0]['brightness'], 45)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            name = sr.save_test_project(root, clips, {}, {})
            other = sr.save_test_project(root, clips, {}, {})
            self.assertNotEqual(name, other)
            self.assertEqual(sr.read_json(root/(name+'.json'))['clips'], clips)

    def test_three_serves_with_one_short_hand_return(self):
        cfg, cuts, balls, people = fixture()
        original = deepcopy(cuts)
        # Higher-confidence peaks from a nearby table moving the other way.
        for j in range(10, 15):
            balls[j].insert(0, [.4+.04*(j-10), .26, .95])
        balls[12] = []
        rows = sr.review(cfg, cuts, balls, people)
        self.assertEqual([row['serving_end'] for row in rows], ['far']*3)
        self.assertEqual(rows[0]['first_flight_s'], 201.05)
        self.assertEqual([row['review'] for row in rows], ['possible_let', 'none', 'none'])
        self.assertEqual(sr.review(cfg, cuts, balls, people[:,::-1]), rows)
        self.assertEqual(cuts, original)

    def test_mirrored_table(self):
        cfg, cuts, balls, people = fixture()
        for frame in balls:
            for p in frame:
                p[0] = 1-p[0]
        people[:,:,[0,2]] = 1-people[:,:,[2,0]]
        people[:,:,5::3] = 1-people[:,:,5::3]
        row = sr.review(cfg, cuts, balls, people)[0]
        self.assertEqual((row['serving_side'], row['serving_end']), ('left', 'far'))
        self.assertEqual(row['review'], 'possible_let')

    def test_incomplete_turn_needs_a_signal_and_a_return_to_the_wrist(self):
        cfg, cuts, balls, people = fixture()
        self.assertEqual(sr.review(cfg, cuts[:2], balls, people)[0]['review'], 'none')
        people[26:32,0,20:23] = [.32,.3,.9]  # Receiver raises a wrist.
        self.assertEqual(sr.review(cfg, cuts[:2], balls, people)[0]['review'], 'possible_let')

    def test_two_serves_then_change_overrides_a_raised_hand(self):
        # An apology after the return must not turn a scoring rally into a let.
        cfg, cuts, balls, people = fixture()
        balls[90:97] = balls[90:97][::-1]
        people[26:32,0,20:23] = [.32,.3,.9]
        # The clip starts mid-match. An earlier attempt may be outside the scan.
        self.assertEqual(sr.review(cfg, cuts, balls, people)[0]['review'], 'possible_let')
        # Now supply the preceding opponent's serve as well.
        cuts.insert(0, dict(start=196., end=199.))
        cfg['start'] = 196.
        balls = [[] for _ in range(40)] + balls
        balls[10:17] = balls[50:57][::-1]
        people = np.concatenate([people[:40], people])
        row = sr.review(cfg, cuts, balls, people)[1]
        self.assertTrue(row['raised_hand'])
        self.assertTrue(row['two_then_change'])
        self.assertEqual(row['review'], 'none')
        self.assertEqual(row['review_reason'], 'two_then_change')

    def test_turns_do_not_bridge_breaks_or_unknown_servers(self):
        sides = ['left', 'right', 'right', 'right', 'left', 'left', None, 'left']
        cuts = [dict(start=s, end=s+3) for s in (0,4,8,12,16,42,46,50)]
        turns = list(sr.service_turns(cuts, sides))
        self.assertEqual([t.count for t in turns], [1,3,3,3,1,1,0,1])
        self.assertEqual([t.position for t in turns], [1,1,2,3,1,1,0,1])
        self.assertTrue(turns[2].change_after)
        self.assertFalse(any(t.change_after for t in turns[4:]))

    def test_short_bounce_can_identify_the_second_attempt_without_a_return(self):
        # Case 12. Coordinates in hundredths of the projected table dimensions.
        cfg, cuts, balls, people = fixture()
        balls[17:24] = [[] for _ in range(7)]
        path = [(38,-50),(28,-36),(21,-43),(14,-35),(11,-36),(7,-22),
                (4,-1),(4,-18),(4,-18),(3,-1),(3,37)]
        for j, (x, y) in enumerate(path, 50):
            balls[j] = [[.5+x*.004, .5+y*.002, .9]]
        rows = sr.review(cfg, cuts, balls, people)
        self.assertEqual([row['review'] for row in rows], ['none','possible_let','none'])
        self.assertEqual(rows[1]['review_reason'], 'extra_serve_and_short_bounce')
        self.assertEqual(rows[1]['serve_number'], 2)
        # The same bounce in a pair followed by a change is insufficient.
        balls[10:17] = balls[10:17][::-1]
        cuts.append(dict(start=212., end=215.))
        balls.extend([[] for _ in range(30)])
        balls[130:137] = balls[10:17]
        people = np.concatenate([people, people[:30]])
        row = sr.review(cfg, cuts, balls, people)[1]
        self.assertEqual((row['review'], row['review_reason']), ('none','two_then_change'))

    def test_three_serves_do_not_excuse_a_late_reset_or_ball_flying_past_hand(self):
        for case in ('late', 'past wrist'):
            with self.subTest(case=case):
                cfg, cuts, balls, people = fixture()
                people[26:32,0,20:23] = [.32,.3,.9]
                if case == 'late':
                    for cut in cuts[1:]:
                        cut['start'] += 3
                        cut['end'] += 3
                    balls[40:40] = [[] for _ in range(30)]
                    people = np.concatenate([people, people[:30]])
                else:
                    balls[24:26] = [[[.72,.44,.9]], [[.75,.44,.9]]]
                row = sr.review(cfg, cuts, balls, people)[0]
                self.assertTrue(row['three_in_sequence'])
                self.assertEqual(row['review'], 'none')

    def test_failed_return_and_ordinary_points_are_not_lets(self):
        for case in ('missing pose', 'another shot', 'changed side', 'break', 'no wrist'):
            with self.subTest(case=case):
                cfg, cuts, balls, people = fixture()
                if case == 'missing pose':
                    people[:] = 0
                elif case == 'another shot':
                    balls[24:27] = [[[.58,.45,.9]], [[.49,.45,.9]], [[.4,.45,.9]]]
                elif case == 'changed side':
                    balls[50:57] = balls[50:57][::-1]
                elif case == 'break':
                    cuts[2] = dict(start=240., end=243.)
                    balls.extend([[] for _ in range(320)])
                    balls[410:417] = balls[90:97]
                    people = np.tile(people, (4,1,1))[:len(balls)]
                else:
                    people[:,1,20:23] = [.85,.45,.95]
                self.assertNotEqual(sr.review(cfg, cuts, balls, people)[0]['review'], 'possible_let')

    def test_stall_at_net_is_not_a_confirmed_let(self):
        cfg, cuts, balls, people = fixture()
        balls[14:24] = [[[.5,.45,.8]] for _ in range(10)]
        row = sr.review(cfg, cuts, balls, people)[0]
        self.assertEqual(row['review'], 'short_near_net')

    def test_interrupted_preparation_has_no_invented_serve(self):
        cfg, cuts, balls, people = fixture()
        balls[50:57] = [[] for _ in range(7)]
        people[50:55,0,20:23] = [.32,.3,.9]
        row = sr.review(cfg, cuts, balls, people)[1]
        self.assertEqual(row['serving_side'], 'unknown')
        self.assertEqual(row['review'], 'interruption')
        self.assertEqual(row['first_flight_s'], '')

    def test_foreshortened_flight_is_only_a_hint(self):
        cfg, cuts, balls, people = fixture()
        balls[50:57] = [[] for _ in range(7)]
        balls[47] = [[.58,.26,.8]]
        for i in range(5):
            balls[50+i] = [[.55-.009*i,.42+.018*i,.8]]
        first, second, _ = sr.review(cfg, cuts, balls, people)
        self.assertEqual(second['side_hint'], 'right')
        self.assertEqual(second['review'], 'weak_flight')
        self.assertEqual(second['serving_side'], 'unknown')
        self.assertFalse(first['same_side_next'])
        balls[47] = []
        self.assertEqual(sr.review(cfg, cuts, balls, people)[1]['side_hint'], '')
