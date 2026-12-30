"""Auto Rally unit tests use synthetic timelines, no model, GPU or footage."""
import csv
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from backend import auto_rally, ball, render
from tracking.rally import intervals, players, refine_points, segment, serve_lead_in


def fixture(n=120, serves=(10,72)):
    sides = np.zeros((4,n))
    sides[0]=1
    flight = np.zeros(n,dtype=bool)
    for t in serves:
        sides[1,t:t+10]=.85
        sides[1,t+10:t+22]=.25
        sides[2,t+7:t+22]=.45
        flight[t+10:t+21]=True
    return (dict(video='test.mp4',start=92.,end=92.+n/10),
            (sides,sides.copy(),np.zeros((n,2)),flight,flight.copy(),flight.copy()))


class PointReviewTests(unittest.TestCase):
    def setUp(self):
        self.cfg, self.inputs = fixture(100, ())
        self.cfg.update(segmentation='experimental', corners=[[.3,.6],[.7,.6],[.6,.5],[.4,.5]],
                        players=[[.12,.25,.38,.75],[.62,.25,.88,.75]])
        self.near, self.far, self.xy, self.flying, self.cross, self.hit = self.inputs
        self.xy[:] = np.nan
        self.clip = dict(start=95.55, serve=96., finish=96.8, end=97.1,
                         reason='serve', confidence='review', crossings=0, onsets=0)

    def review(self):
        return refine_points(self.cfg, self.inputs, [self.clip])

    def flight(self, a, b):
        self.xy[a:b,0] = np.linspace(.36,.64,b-a)
        self.xy[a:b,1] = .55
        self.flying[a:b] = self.cross[a:b] = True

    def test_off_table_motion_and_an_isolated_peak_do_not_verify_a_serve(self):
        self.xy[40:47] = np.column_stack([np.linspace(.1,.25,7),np.full(7,.4)])
        self.flying[40:47] = True
        self.hit[41] = True
        self.xy[44] = [.52,.51]
        self.assertEqual(self.review(), [])
        self.flight(43,46)
        self.assertEqual(self.review(), [self.clip])

    def test_missing_data_and_short_duration_alone_do_not_remove_a_point(self):
        self.assertEqual(self.review(), [self.clip])
        self.flight(41,46)
        self.assertEqual(self.review(), [self.clip])

    def test_short_play_inside_long_clip_rechecks_serve_without_moving_cut(self):
        self.clip.update(start=94., confidence='high')
        self.far[1,21:30] = .8
        self.flight(31,44)
        self.hit[35] = True
        event, = self.review()
        self.assertEqual((event['start'], event['end']), (94., 97.1))
        self.assertEqual((event['serve'], event['finish']), (94.9, 96.8))
        self.assertEqual((event['crossings'], event['onsets']), (13, 1))
        self.assertEqual(event['confidence'], 'review')

    def test_flag_below_two_seconds_without_forcing_a_longer_point(self):
        self.clip.update(start=94., confidence='high', finish=97.999, end=98.3)
        self.assertEqual(self.review(), [dict(self.clip, confidence='review')])
        self.clip['finish'] = 98.
        self.assertEqual(self.review(), [self.clip])

    def test_isolated_motion_during_prep_does_not_count_as_play(self):
        self.clip.update(start=94.)
        self.far[1,21:32] = .8
        self.flight(25,26)
        self.flight(32,44)
        event, = self.review()
        self.assertEqual(event['serve'], 95.)
        self.assertEqual(event['crossings'], 12)

    def test_very_short_seed_can_have_a_continuing_exchange(self):
        self.flight(40,48)
        self.near[0,48:58] = 0
        self.far[2,53:55] = .85
        self.flight(49,60)
        event, = self.review()
        self.assertEqual((event['serve'], event['finish']), (96., 98.2))
        self.assertEqual(event['crossings'], 19)

    def test_recover_late_seed_with_separate_preparation_and_play(self):
        self.near[1,7:17] = .8
        self.flight(17,28)
        self.flight(29,42)
        self.hit[24] = True
        event, = self.review()
        self.assertEqual((event['start'],event['serve']), (92.2,93.5))
        self.assertEqual((event['crossings'],event['onsets']), (24,1))
        self.assertEqual(self.clip['serve'], 96.)
        self.assertEqual(event['finish'],self.clip['finish'])
        self.cfg['highlight_seconds'] = 4
        project = auto_rally.project_data(self.cfg, [event], 'short')
        self.assertEqual(auto_rally.highlight_indices(project), [])

    def test_late_seed_after_exchange_restores_play_instead_of_dead_time(self):
        self.near[1,6:12] = .8
        self.flight(13, 24)
        self.flight(26, 34)
        self.xy[26:34,0] = self.xy[26:34,0][::-1]
        event, = self.review()
        self.assertEqual((event['start'], event['serve']), (92., 93.1))
        self.assertEqual((event['finish'], event['end']), (96., 96.3))
        self.assertEqual(event['crossings'], 19)
        self.flight(41, 44)  # New play in the seed.
        self.assertEqual(self.review(), [self.clip])
        self.flying[41:44] = self.cross[41:44] = False
        self.flight(26, 34)  # No reverse direction.
        self.assertEqual(self.review(), [self.clip])

    def test_fast_drive_follows_secondary_peaks_to_the_hidden_player(self):
        self.clip.update(finish=98., end=98.3)
        self.flight(44, 59)
        self.near[0,59:70] = 0
        self.far[2,63:65] = .8
        self.xy[62:66] = [[.56,.48], [.42,.55], [.63,.53], [.64,.54]]
        self.flying[63:65] = self.cross[63:65] = True
        balls = [[] for _ in self.xy]
        balls[64] = [[.63,.53,.9], [.28,.51,.6]]
        balls[65] = [[.64,.54,.9], [.09,.49,.6]]
        balls[66] = [[.10,.37,.6]]

        def detect():
            return refine_points(self.cfg, self.inputs, [self.clip], balls)[0]

        self.assertEqual(self.review(), [self.clip])
        self.assertEqual(detect()['end'], 99.4)
        self.cfg['players'].reverse()  # Wrong end obscured.
        self.assertEqual(detect(), self.clip)
        self.cfg['players'].reverse()
        for i in (64, 65, 66):
            sample = balls[i].pop()
            self.assertEqual(detect(), self.clip)
            balls[i].append(sample)
        self.far[2] = 0
        self.assertEqual(detect(), self.clip)

    def test_respect_start_and_previous_end(self):
        self.far[1,:10] = .7
        self.flight(10,42)
        event, = self.review()
        self.assertEqual(event['start'], self.cfg['start'])
        prev = dict(self.clip, start=92., serve=92.1, finish=92.4, end=92.7)
        first, second = refine_points(self.cfg, self.inputs, [prev,self.clip])
        self.assertEqual(second['start'],first['end'])

    def test_no_backtracking_into_an_earlier_pass_or_without_a_stance(self):
        self.flight(15,23)
        self.flight(37,44)
        self.near[1,5:15] = .8
        self.assertEqual(self.review(), [self.clip])
        self.near[1] = 0
        self.flight(23,37)
        self.assertEqual(self.review(), [self.clip])

    def late_return(self):
        self.clip.update(finish=98.,end=98.3)
        self.flight(45,60)
        self.near[0,60:72] = 0
        self.far[2,65:67] = .85
        self.flight(61,72)

    def test_short_point_with_hidden_player_can_need_both_ends(self):
        self.late_return()
        self.far[1,12:20] = .8
        self.flight(20,45)
        event, = self.review()
        self.assertLess(event['start'], self.clip['start'])
        self.assertGreater(event['finish'], self.clip['finish'])
        self.assertLessEqual(event['end'], self.cfg['end'])
        later = dict(self.clip, start=99.2, serve=99.4, finish=99.7, end=100.)
        first, second = refine_points(self.cfg, self.inputs, [self.clip, later])
        self.assertLessEqual(first['end'], second['start'])
        self.assertGreater(first['finish'], self.clip['finish'])
        # A closer point leaves too little evidence to extend this one.
        later.update(start=99.)
        first, _ = refine_points(self.cfg, self.inputs, [self.clip, later])
        self.assertEqual(first['finish'], self.clip['finish'])

    def test_no_extension_for_a_single_swing_or_stopped_ball(self):
        self.late_return()
        self.far[2,65] = 0
        self.assertEqual(self.review(), [self.clip])
        self.far[2,65] = .8
        self.xy[60:65] = [.45,.52]
        self.flying[60:65] = self.cross[60:65] = False
        self.assertEqual(self.review(), [self.clip])

    def wide_exchange(self, side):
        self.clip.update(finish=98., end=98.3)
        self.flight(50,52)
        # Outbound smash, one missing bin, then a return towards the table.
        self.xy[58:61,0] = .5 + side*.4*np.array([.3,.65,1.])
        self.xy[58:61,1] = .55
        self.flying[59:61] = True
        self.xy[63:69,0] = .5 + side*.4*np.array([.36,.25,.18,.11,.06,.01])
        self.xy[63:69,1] = .55
        self.flying[63:69] = self.cross[63:69] = True
        self.near[0,60:70] = 0
        self.far[2,66:68] = .8

    def test_recover_wide_return_to_either_side_with_sparse_crossings(self):
        for side in (-1, 1):
            with self.subTest(side=side):
                self.wide_exchange(side)
                event, = self.review()
                self.assertEqual((event['finish'], event['end']), (99.1, 99.4))
                self.assertEqual(event['crossings'], 8)
                self.assertEqual(event['start'], self.clip['start'])

    def test_wide_return_requires_reversal_and_opponent_motion(self):
        self.wide_exchange(1)
        self.far[2] = 0
        self.assertEqual(self.review(), [self.clip])
        self.far[2,66:68] = .8
        self.xy[63:69,0] = 1 - self.xy[63:69,0]  # Unrelated flight from the other side.
        self.assertEqual(self.review(), [self.clip])
        self.xy[63:69,0] = np.linspace(.51,.65,6)  # Still going away.
        self.assertEqual(self.review(), [self.clip])
        self.xy[63:] = np.nan
        self.flying[63:] = self.cross[63:] = False
        self.assertEqual(self.review(), [self.clip])

    def missing_lob(self):
        self.clip.update(finish=98., end=98.3)
        self.flight(44, 58)
        self.xy[56:59] = [[.50,.55], [.40,.55], [.24,.59]]
        self.flying[58] = True
        self.near[0,56:] = 0
        self.far[1,56:83] = .48
        # The apex is missing. Ball drops on the right and bounces up.
        self.xy[73:83,0] = .64
        self.xy[73:83,1] = [.30,.42,.54,.46,.40,.36,.35,.36,.38,.41]
        self.flying[74:78] = self.flying[81:83] = True
        self.far[2,83:85] = .9
        self.xy[83:89] = [[.63,.45], [.59,.48], [.55,.52], [.53,.54], [.55,.52], [.56,.54]]
        self.cross[83:87] = self.flying[83:89] = True

    def test_missing_lob_recovers_smash_and_stops_at_reversal(self):
        self.missing_lob()
        event, = self.review()
        self.assertEqual((event['finish'], event['end']), (100.9, 101.2))
        self.assertEqual(event['crossings'], 18)
        self.cfg['players'].reverse()
        self.inputs = (self.far, self.near, *self.inputs[2:])
        self.assertEqual(self.review(), [event])
        self.xy[:,0] = 1 - self.xy[:,0]
        self.cfg['players'].reverse()
        self.assertEqual(self.review(), [event])

    def test_missing_lob_requires_a_waiting_opponent_bounce_and_drive(self):
        self.missing_lob()
        for data, index, replacement in [
            (self.far, (1, slice(61, 72)), .1),   # Relaxed before ball returned.
            (self.far, (2, slice(83, 85)), 0),    # No swing.
            (self.xy, (58, 0), .40),              # No outgoing drive.
            (self.xy, (73, 1), .52),              # No high descent.
            (self.xy, (slice(76, 83), 1), .56),   # No bounce.
            (self.xy, (slice(73, 83), 0), .36),   # Wrong side.
            (self.xy, (slice(83, 89), 0), .63),   # Ball stays there.
        ]:
            original = data[index].copy()
            data[index] = replacement
            with self.subTest(index=index, replacement=replacement):
                self.assertEqual(self.review(), [self.clip])
            data[index] = original

    def test_missing_lob_respects_next_point_and_source_end(self):
        self.missing_lob()
        later = dict(self.clip, start=100.5, serve=101., finish=101.5, end=101.8)
        first, _ = refine_points(self.cfg, self.inputs, [self.clip, later])
        self.assertEqual(first, self.clip)
        self.cfg['end'] = 101.
        event, = self.review()
        self.assertEqual(event['end'], 101.)

    def lob_exchange(self):
        self.clip.update(finish=98., end=98.3)
        self.flight(44,57)
        # Both players remain visible. From the camera the ball moves
        # almost vertically, so there are no further horizontal crossings.
        self.xy[57:63,0] = np.linspace(.61,.50,6)
        self.xy[57:63,1] = [.41,.36,.31,.32,.36,.41]
        self.xy[63:91,0] = .50
        self.xy[63:91,1] = np.tile([.46,.51,.54,.49],7)
        self.flying[57:91] = True
        self.near[2,65:67] = self.near[2,81:83] = .9
        self.far[2,73:75] = self.far[2,88:90] = .85

    def test_lob_keeps_alternating_returns_and_changes_highlight_selection(self):
        self.lob_exchange()
        event, = self.review()
        self.assertEqual((event['start'], event['serve']), (95.55, 96.))
        self.assertEqual((event['finish'], event['end']), (101.3, 101.6))
        self.cfg['highlight_seconds'] = 4
        project = auto_rally.project_data(self.cfg, [event], 'lob')
        self.assertEqual(auto_rally.highlight_indices(project), [0])

    def test_no_lob_extension_after_a_miss_or_one_player_gesturing(self):
        self.lob_exchange()
        self.far[2] = 0
        self.assertEqual(self.review(), [self.clip])
        self.far[2,66] = 1  # Simultaneous motion is not a return.
        self.assertEqual(self.review(), [self.clip])
        self.lob_exchange()
        self.flying[63:71] = False
        self.assertEqual(self.review(), [self.clip])
        self.lob_exchange()
        self.flying[67:76] = False  # Later movement after a break.
        self.assertEqual(self.review(), [self.clip])

    def test_lob_stops_before_next_clip_and_does_not_cross_source_end(self):
        self.lob_exchange()
        later = dict(self.clip, start=100., serve=100.5, finish=101., end=101.3)
        first, second = refine_points(self.cfg, self.inputs, [self.clip, later])
        self.assertGreater(first['end'], self.clip['end'])
        self.assertLessEqual(first['end'], second['start'])
        self.cfg['end'] = 101.4
        event, = self.review()
        self.assertEqual(event['end'], self.cfg['end'])


class ServeLeadInTests(unittest.TestCase):
    def serve(self, flight_at=29, hidden=True):
        cfg, signals = fixture(100, (30,))
        cfg.update(segmentation='experimental',
                   corners=[[.3,.6],[.7,.6],[.6,.5],[.4,.5]],
                   players=[[.12,.25,.38,.75],[.62,.25,.88,.75]])
        receiver, server, xy, flying, cross, _ = signals
        receiver[1,10:30] = .8
        if hidden:
            server[0,10:30] = 0
        xy[:] = np.nan
        xy[flight_at-1:flight_at+4] = [[x,.55] for x in (.68,.63,.55,.47,.39)]
        flying[flight_at:flight_at+4] = cross[flight_at:flight_at+4] = True
        return cfg, signals

    def test_hidden_server_on_either_side_changes_only_clip_in(self):
        cfg, signals = self.serve()
        baseline, = segment(dict(cfg, segmentation='classic'), signals)
        self.assertEqual(baseline['start'], 95.25)
        self.assertEqual(segment(dict(cfg, players=[]), signals), [baseline])
        cut, = segment(cfg, signals)
        self.assertEqual(cut, dict(baseline, start=93.6))
        # Swap players and mirror the flight. No audio is required.
        signals[2][:,0] = 1 - signals[2][:,0]
        silent = np.zeros_like(signals[5])
        mirrored = (signals[1], signals[0], *signals[2:5], silent)
        self.assertEqual(segment(cfg, mirrored), [dict(cut, onsets=0)])
        for result in (baseline, cut):
            project = auto_rally.project_data(dict(cfg, highlight_seconds=1.5), [result], 'toss')
            self.assertEqual(auto_rally.highlight_indices(project), [])

    def test_visible_server_toss_and_already_covered_stance(self):
        cfg, signals = self.serve(flight_at=36, hidden=False)
        self.assertEqual(segment(cfg, signals)[0]['start'], 94.3)
        cfg, signals = self.serve(flight_at=41, hidden=False)
        self.assertEqual(segment(cfg, signals), segment(dict(cfg, players=[]), signals))

    def test_single_missing_position_needs_consistent_travel_on_both_sides(self):
        cfg, signals = self.serve()
        _, _, xy, flying, cross, _ = signals
        xy[30] = np.nan
        flying[30:32] = cross[30:32] = False
        self.assertEqual(segment(cfg, signals)[0]['start'], 93.6)
        xy[32,0] = .59  # A reversal across the gap could be another ball.
        self.assertEqual(segment(cfg, signals)[0]['start'], 95.25)
        xy[32,0] = .39
        cross[32] = False
        self.assertEqual(segment(cfg, signals)[0]['start'], 95.25)

    def test_weak_or_unrelated_motion_does_not_move_the_cut(self):
        for case in ('no stance', 'tracking gap', 'other table', 'jitter', 'slow roll', 'pass'):
            with self.subTest(case=case):
                cfg, signals = self.serve(flight_at=23 if case == 'pass' else 29)
                receiver, _, xy, _, cross, _ = signals
                if case == 'no stance':
                    receiver[1,10:30] = 0
                elif case == 'tracking gap':
                    xy[30:32] = np.nan
                elif case == 'other table':
                    cross[29:33] = False
                elif case == 'jitter':
                    xy[28:33,0] = [.6,.4,.6,.4,.6]
                elif case == 'slow roll':
                    xy[28:33,0] = np.linspace(.54, .46, 5)
                self.assertEqual(segment(cfg, signals), segment(dict(cfg, players=[]), signals))

    def test_match_start_and_previous_clip_are_hard_limits(self):
        lateral = np.full(40, np.nan)
        lateral[9:14] = [.45,.3,.1,-.1,-.3]
        cross = np.zeros(40, dtype=bool)
        cross[10:14] = True
        waiting = np.arange(40) < 9
        for lower, expected in ((0, 0), (4, 4), (6, 17), (10, 17)):
            self.assertEqual(serve_lead_in(17, 30, lower, lateral, cross, cross, waiting), expected)


class ExperimentalSegmentationTests(unittest.TestCase):
    def interrupted_exchange(self, gap, second_stance=False):
        cfg, features = fixture(130, (10, 73) if second_stance else (10,))
        a, b, _, flying, cross, _ = features
        stop = 73 if second_stance else 90
        for side in (a, b):
            side[1, 32:stop] = .25
            side[2, 32:stop] = .48
        flying[22:90] = cross[22:90] = True
        a[:3, gap] = 0
        return cfg, features

    def test_flight_and_return_bridge_a_lost_pose(self):
        cfg, signals = self.interrupted_exchange(slice(45, 63))
        classic = segment(dict(cfg, segmentation='classic'), signals)
        self.assertEqual(segment(cfg, signals), classic)
        self.assertEqual(classic[0]['finish'], 96.7)
        joined = segment(dict(cfg, segmentation='experimental'), signals)
        self.assertEqual(len(joined), 1)
        self.assertEqual(joined[0]['serve'], classic[0]['serve'])
        self.assertEqual(joined[0]['finish'], 101.)

    def test_bridge_requires_both_flight_and_prompt_recovery(self):
        for gap, keep_ball in [(slice(45, 63), False), (slice(45, 85), True)]:
            cfg, signals = self.interrupted_exchange(gap)
            if not keep_ball:
                signals[3][gap] = False
            self.assertEqual(segment(dict(cfg, segmentation='experimental'), signals),
                             segment(cfg, signals))

    def test_lost_pose_is_not_a_rest_before_another_serve(self):
        cfg, signals = self.interrupted_exchange(slice(48, 58), second_stance=True)
        classic = segment(cfg, signals)
        self.assertEqual(len(classic), 2)
        joined = segment(dict(cfg, segmentation='experimental'), signals)
        self.assertEqual(len(joined), 1)
        self.assertEqual(joined[0]['finish'], classic[1]['finish'])

    def test_visible_pause_still_separates_two_serves(self):
        cfg, signals = fixture()
        classic = segment(cfg, signals)
        self.assertEqual(len(classic), 2)
        self.assertEqual(segment(dict(cfg, segmentation='experimental'), signals), classic)

    def late_return(self, n=120, serves=(10, 72)):
        cfg, signals = fixture(n, serves)
        cfg.update(segmentation='experimental',
                   corners=[[.4,.55],[.6,.55],[.6,.45],[.4,.45]])
        a, b, xy, _, _, hit = signals
        # The original finish is bin 32. Both poses vanish, then only the
        # receiver recovers. Two ball observations straddle a missing sample.
        a[0, 33:40] = 0
        b[0, 34:37] = 0
        b[2, 37] = .75
        hit[38] = True
        xy[:] = np.nan
        xy[35], xy[37] = [.53, .54], [.52, .49]
        return cfg, signals

    def test_single_receiver_can_finish_a_return_after_occlusion(self):
        cfg, signals = self.late_return()
        classic = segment(dict(cfg, segmentation='classic'), signals)
        cuts = segment(cfg, signals)
        self.assertEqual(classic[0]['end'], 95.5)
        self.assertEqual(cuts[0]['finish'], 96.1)
        self.assertEqual(cuts[0]['end'], 96.4)
        self.assertEqual(cuts[0]['start'], classic[0]['start'])
        self.assertEqual(cuts[1:], classic[1:])
        self.assertEqual(cuts, segment(cfg, (signals[1], signals[0], *signals[2:])))

    def test_return_requires_correlated_evidence(self):
        for case in ('visible', 'silent', 'no swing', 'one sample', 'roll', 'other table'):
            with self.subTest(case=case):
                cfg, signals = self.late_return()
                a, b, xy, _, _, hit = signals
                if case == 'visible':
                    a[0] = b[0] = 1
                elif case == 'silent':
                    hit[38] = False
                elif case == 'no swing':
                    b[2, 37] = 0
                elif case == 'one sample':
                    xy[35] = np.nan
                elif case == 'roll':
                    xy[35] = [.53, .49]
                else:
                    xy[:, 0] -= .25
                self.assertEqual(segment(cfg, signals),
                                 segment(dict(cfg, segmentation='classic'), signals))

    def test_repeated_crossings_extend_return_but_preserve_next_serve(self):
        cfg, signals = self.late_return()
        signals[0][0, 40:60] = 0  # One player stays hidden through the exchange.
        flying, cross = signals[3:5]
        flying[40:44] = cross[40:44] = True
        flying[50] = cross[50] = True
        self.assertEqual(segment(cfg, signals)[0]['finish'], 96.6)
        # Keep the next clip's full lead-in even if crossings persist.
        flying[44:74] = cross[44:74] = True
        classic = segment(dict(cfg, segmentation='classic'), signals)
        cuts = segment(cfg, signals)
        self.assertEqual(len(cuts), 2)
        self.assertEqual(cuts[1], classic[1])
        self.assertEqual(cuts[0]['end'], 99.4)
        self.assertLessEqual(cuts[0]['end'], cuts[1]['start'])

    def test_recovered_return_stops_at_source_end(self):
        cfg, signals = self.late_return(n=40, serves=(10,))
        cut, = segment(cfg, signals)
        self.assertEqual(cut['end'], cfg['end'])
        self.assertLessEqual(cut['finish'], cut['end'])


class TrackedHighlightTests(unittest.TestCase):
    def setUp(self):
        self.job = render.RenderJob('track', Path('source.mp4'), [], .5, 0, '', '', '', out_height=720)
        self.clips = [render.Clip(i, i+1, False, self.job.video_path, brightness=20,
                                  color={'gamma':1.1}) for i in (0, 2, 4)]
        self.clean = render.RenderJob('track', self.job.video_path, self.clips[::2], .5, 0, '', '', '',
                                      output_basename='Highlight_over_5s',
                                      out_height=720, cancel=self.job.cancel)
        self.cfg = dict(video='source.mp4', output_mode='both', ball_track={'width':8}, area=(0.,0.,.9,1.),
                        corners=[(.2,.45),(.7,.45),(.7,.65),(.2,.65)], end=10.)
        self.data = {'points':[[.1,.2,.5,1,0],[.2,.3,.5,1,0]]}

    def finish(self, child):
        child.status = 'done'
        child.output_file = child.output_basename+'.mp4'

    def export(self):
        with patch.object(render, 'run_job', side_effect=self.finish) as render_job:
            auto_rally.export_videos(self.job, self.clean, self.clean.clips, self.cfg, 'Highlight', 78)
        return render_job

    def test_tracks_only_selected_and_keeps_missed_rallies(self):
        with patch.object(ball, 'track_ranges', return_value=['key',None]) as track, \
             patch.object(ball, 'load', return_value=self.data):
            export = self.export()
        self.assertEqual(self.job.status, 'done', self.job.error)
        self.assertEqual(track.call_args.args[1:3], ([(0,1),(4,5)],self.cfg['area']))
        self.assertEqual(export.call_count, 2)
        self.assertEqual(self.job.tracked_highlight_file, 'Highlight_BallTrack_over_5s.mp4')
        self.assertIn('Ball Track 1/2', self.job.message)
        child = export.call_args.args[0]
        self.assertEqual(child.out_height, 720)
        self.assertEqual([(c.start,c.end) for c in child.clips], [(0,1),(4,5)])
        self.assertFalse(child.highlight_indices)
        first, second = child.clips
        self.assertEqual(first.trail, dict(key='key',enabled=True,replay=False,width=8))
        self.assertEqual((first.brightness,first.color), (20,{'gamma':1.1}))
        self.assertIsNone(second.trail)
        self.assertTrue(all(c.trail is None for c in self.clips))

    def test_forces_rally_geometry_instead_of_unrelated_source_track(self):
        self.cfg['track_key'] = 'other-detector'
        self.cfg['ball_track']['hidden'] = [(4.15,4.18)]
        self.data['points'].extend([[4.1,.2,.4,1,1],[4.2,.4,.5,1,1]])
        with patch.object(ball, 'track_ranges', return_value=['a','b']) as track, patch.object(
                ball, 'load', return_value=self.data):
            export = self.export()
        self.assertEqual(track.call_args.args[2:4], (self.cfg['area'], self.cfg['corners']))
        first, second = export.call_args.args[0].clips
        self.assertIsNone(first.trail_span)
        self.assertEqual(first.trail['key'], 'a')
        self.assertIsNone(second.trail)

    def test_tracked_only_editor_keeps_edit_and_skips_plain_video(self):
        self.cfg['output_mode'] = 'tracked'
        self.clean.intro_seconds = 3
        self.clean.slow_ratio = .35
        self.clips[0].slowmo = True
        with patch.object(ball, 'track_ranges', return_value=['a']), patch.object(
                ball, 'load', return_value=self.data), patch.object(render, 'run_job', side_effect=self.finish) as export:
            auto_rally.export_videos(self.job, self.clean, self.clips[:1], self.cfg, 'Highlight')
        self.assertEqual(self.job.status, 'done', self.job.error)
        export.assert_called_once()
        child = export.call_args.args[0]
        self.assertEqual((child.intro_seconds, child.slow_ratio), (3, .35))
        self.assertTrue(child.clips[0].slowmo)
        self.assertFalse(self.job.highlight_file)
        self.assertEqual(self.job.output_file, self.job.tracked_highlight_file)

    def test_analysis_renders_only_the_requested_videos(self):
        events = [dict(start=i, end=i+length, serve=i, finish=i+length,
                       confidence='high', reason='serve', crossings=8, onsets=4)
                  for i, length in [(0, 7), (10, 5), (20, 6)]]
        cases = [
            ('full', 5, ['Full_Rallies'], [0,10,20]),
            ('tracked', 5, ['Highlight_BallTrack_over_5s'], [0,20]),
            ('both', 5, ['Highlight_over_5s','Highlight_BallTrack_over_5s'], [0,20]),
            ('full', 7, ['Full_Rallies'], [0,10,20]),
            ('tracked', 7, [], []),
            ('both', 7, [], []),
        ]
        for mode, threshold, names, starts in cases:
            with self.subTest(mode=mode, threshold=threshold), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                projects = root/'projects'
                projects.mkdir()
                cfg = dict(self.cfg, start=0., end=30., output_mode=mode, highlight_seconds=threshold)
                job = render.RenderJob('test', self.job.video_path, [], .5, 0, '', '', '')
                with (
                    patch.object(auto_rally, 'ROOT', root),
                    patch.object(auto_rally, 'cache_dir', return_value=root),
                    patch.object(auto_rally, 'detect', return_value=events),
                    patch.object(ball, 'LOCK'),
                    patch.object(auto_rally, '_tracked_clips', side_effect=lambda job, clips, *args: clips) as track,
                    patch.object(render, 'run_job', side_effect=self.finish) as export,
                ):
                    auto_rally.run(job,cfg,projects)
                self.assertEqual(job.status, 'done', job.error)
                self.assertEqual(job.rally_count, 3)
                self.assertEqual(job.highlight_indices, [0,2] if threshold==5 else [])
                self.assertTrue((projects/(job.rally_project+'.json')).exists())
                self.assertEqual(export.call_count, len(names))
                self.assertEqual(track.called, bool(names) and mode!='full')
                if track.called:
                    self.assertEqual([c.start for c in track.call_args.args[1]], starts)
                for name, call in zip(names, export.call_args_list, strict=True):
                    child = call.args[0]
                    self.assertTrue(child.output_basename.startswith(name+'_'))
                    self.assertFalse(child.highlight_indices)
                    self.assertEqual([c.start for c in child.clips], starts)
                self.assertEqual(bool(job.output_file), bool(names))
                self.assertEqual(bool(job.highlight_file), mode=='both' and bool(names))
                self.assertEqual(bool(job.tracked_highlight_file), mode!='full' and bool(names))
                if not names:
                    self.assertIn('No video exported', job.message)

    def test_only_possible_lets_are_filtered_and_recoverable_in_all_modes(self):
        events = [dict(start=i, end=i+length, serve=i, finish=i+length, confidence='high',
                       reason='serve', crossings=8, onsets=4, serve_review=dict(review=label))
                  for i, length, label in [(0,7,'possible_let'), (10,5,'interruption'), (20,6,'short_near_net')]]
        for mode in ('full','tracked','both'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                projects = root/'projects'
                projects.mkdir()
                cfg = dict(self.cfg, start=0., end=30., output_mode=mode, highlight_seconds=5,
                           segmentation='experimental')
                job = render.RenderJob('test', self.job.video_path, [], .5, 0, '', '', '')
                with (
                    patch.object(auto_rally, 'ROOT', root),
                    patch.object(auto_rally, 'cache_dir', return_value=root),
                    patch.object(auto_rally, 'detect', return_value=events),
                    patch.object(ball, 'LOCK'),
                    patch.object(auto_rally, '_tracked_clips', side_effect=lambda job, clips, *args: clips) as track,
                    patch.object(render, 'run_job', side_effect=self.finish) as export,
                ):
                    auto_rally.run(job,cfg,projects)
                self.assertEqual(job.status, 'done', job.error)
                self.assertEqual((job.rally_count,job.highlight_indices), (2,[1]))
                self.assertEqual(export.call_count, 2 if mode=='both' else 1)
                for call in export.call_args_list:
                    self.assertEqual([c.start for c in call.args[0].clips], [10,20] if mode=='full' else [20])
                if mode != 'full':
                    self.assertEqual([c.start for c in track.call_args.args[1]], [20])
                project = json.loads((projects/(job.rally_project+'.json')).read_text(encoding='utf8'))
                self.assertEqual([c['rally']['id'] for c in project['clips']], [2,3])
                self.assertEqual(project['auto_rally']['let_recovery'], job.let_recovery)
                self.assertEqual(job.let_recovery['count'], 1)
                original = json.loads((projects/(job.let_recovery['project']+'.json')).read_text(encoding='utf8'))
                self.assertEqual([c['rally']['id'] for c in original['clips']], [1,2,3])
                self.assertFalse(auto_rally.skipped_lets(original))
                original['auto_rally'].update(segmentation='classic', skip_lets=True)
                self.assertFalse(auto_rally.skipped_lets(original))
                with (root/'temp'/(job.rally_project+'.csv')).open(encoding='utf-8-sig') as file:
                    rows = list(csv.DictReader(file))
                self.assertEqual([row['skipped_let'] for row in rows], ['1','0','0'])
                self.assertEqual([row['in_highlight'] for row in rows], ['0','0','1'])

    def test_tracking_failure_preserves_clean_exports(self):
        with patch.object(ball, 'track_ranges', return_value=[None,None]):
            self.assertEqual(self.export().call_count, 1)
        self.assertEqual(self.job.status, 'error')
        self.assertIn('No reliable ball track', self.job.error)
        self.assertEqual((self.job.output_file,self.job.highlight_file), ('Highlight_over_5s.mp4','Highlight_over_5s.mp4'))
        self.assertFalse(self.job.tracked_highlight_file)
        self.assertFalse(ball.LOCK.locked())

    def test_cancel_during_tracking_releases_lock_and_keeps_clean_files(self):
        def cancel(*args):
            self.job.cancel.set()
            raise RuntimeError('Tracking cancelled')
        with patch.object(ball, 'track_ranges', side_effect=cancel):
            self.assertEqual(self.export().call_count, 1)
        self.assertEqual(self.job.status, 'cancelled')
        self.assertEqual(self.job.highlight_file, 'Highlight_over_5s.mp4')
        self.assertFalse(self.job.tracked_highlight_file)
        self.assertFalse(ball.LOCK.locked())


class RallyTests(unittest.TestCase):
    def test_brightness_survives_project_and_full_export(self):
        cfg,features=fixture()
        events=segment(cfg,features)
        cfg['highlight_seconds']=0
        stats=dict(p99=.94,sat=.43,mean=.28,hist=[1/32]*32)
        look=dict(brightness=30,color=render.derive_color(30,stats),
                  frame_stats=stats,brightness_auto=True,source_mode='auto')
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            projects=root/'projects'
            projects.mkdir()
            job=render.RenderJob('bright',root/'test.mp4',[],.5,0,'','','')
            def finish(child):
                child.status='done'
            with patch.object(auto_rally,'ROOT',root),patch.object(render,'OUT_DIR',root), \
                 patch.object(auto_rally,'cache_dir',return_value=root), \
                 patch.object(auto_rally,'detect',return_value=events) as detect, \
                 patch.object(render,'run_job',side_effect=finish) as export,patch.object(auto_rally.ball,'LOCK'):
                auto_rally.run(job,cfg,projects,look)
            self.assertEqual(job.status,'done',job.error)
            detect.assert_called_once_with(job,cfg,root)
            self.assertTrue((root/'temp'/(job.rally_project+'.csv')).is_file())
            self.assertFalse(list(root.glob('*.csv')))
            saved=json.loads((projects/(job.rally_project+'.json')).read_text())
            self.assertNotIn('look',saved['auto_rally'])
            self.assertTrue(saved['brightness_auto'])
            self.assertEqual(saved['source_modes'],{cfg['video']:'auto'})
            self.assertEqual(saved['source_stats'],{cfg['video']:stats})
            child=export.call_args.args[0]
            self.assertEqual(job.highlight_indices,[0,1])
            self.assertFalse(child.highlight_indices)
            self.assertEqual(len(child.clips),2)
            for clip,data in zip(child.clips,saved['clips'],strict=True):
                self.assertEqual(clip.brightness,data['brightness'])
                self.assertEqual(clip.color,data['color'])
                self.assertEqual((clip.brightness,clip.color),(30,look['color']))

    def test_manual_global_and_legacy_brightness(self):
        cfg,features=fixture()
        events=segment(cfg,features)
        for look in [{},dict(brightness=-10,brightness_all=-10),
                     dict(brightness=0,source_mode='manual',brightness_auto=True)]:
            p=auto_rally.project_data(cfg,events,'Auto',look)
            self.assertEqual(p['brightness_all'],look.get('brightness_all'))
            self.assertEqual(p['source_modes'].get(cfg['video']),look.get('source_mode'))
            self.assertEqual(p['brightness_auto'],look.get('brightness_auto',False))
            for clip in p['clips']:
                self.assertEqual(clip['brightness'],look.get('brightness',0))
                self.assertIsNone(clip['color'])

    def test_highlight_uses_strict_play_duration_and_preserves_order(self):
        project={'auto_rally':{},'clips':[]}
        for i,seconds in enumerate([8.,8.1,7.9,9.7],1):
            rally=dict(id=i,serve=i*15.,finish=i*15.+seconds,duration=seconds,
                       confidence='high',reason='serve')
            project['clips'].append(dict(start=rally['serve']-.45,end=rally['finish']+.3,rally=rally))
        self.assertEqual(auto_rally.highlight_indices(project),[1,3])
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'report.csv'
            auto_rally.write_csv(project,path)
            with path.open(encoding='utf-8-sig') as f:
                rows=list(csv.DictReader(f))
            self.assertEqual([row['in_highlight'] for row in rows],['0','1','0','1'])
        project['auto_rally']['highlight_seconds']=8.1
        self.assertEqual(auto_rally.highlight_indices(project),[3])
        project['auto_rally']['highlight_seconds']=9.7
        self.assertEqual(auto_rally.highlight_indices(project),[])
        project['auto_rally']['highlight_seconds']=0
        self.assertEqual(auto_rally.highlight_indices(project),[0,1,2,3])

    def test_dual_export_reuses_segments_and_skips_empty_highlight(self):
        def encode(job,clip,target,*args,**kwargs):
            target.write_text(str(clip.start))
        def concat(paths,target,*args,**kwargs):
            target.write_text(''.join(p.read_text() for p in paths))
        info=dict(width=1280,height=720,fps=50,has_audio=True)
        for n,chosen in [(3,[0,2]),(1,[0]),(2,[1]),(2,[])]:
            with self.subTest(n=n,chosen=chosen), tempfile.TemporaryDirectory() as folder:
                root=Path(folder)
                clips=[render.Clip(i,i+1,False) for i in range(n)]
                job=render.RenderJob('test',root/'source.mp4',clips,.5,0,'','','',
                                     output_basename='Full_Rallies',highlight_indices=chosen,
                                     highlight_basename='Highlight_over_8s')
                with patch.object(render,'OUT_DIR',root),patch.object(render,'TEMP_DIR',root), \
                     patch.object(render,'probe_video',return_value=info), \
                     patch.object(render,'render_real',side_effect=encode) as encoder, \
                     patch.object(render,'concat_segments',side_effect=concat):
                    render.run_job(job)
                self.assertEqual(job.status,'done',job.error)
                self.assertEqual(encoder.call_count,n)
                self.assertEqual((root/job.output_file).read_text(),''.join(map(str,range(n))))
                if chosen:
                    self.assertEqual((root/job.highlight_file).read_text(),''.join(map(str,chosen)))
                else:
                    self.assertFalse(job.highlight_file)
                    self.assertFalse(list(root.glob('Highlight*.mp4')))

    def test_time_and_padding_are_independent(self):
        cfg,features=fixture()
        cuts=segment(cfg,features)
        self.assertEqual(len(cuts),2)
        self.assertLess(cuts[0]['end'],cuts[1]['start'])
        p=auto_rally.project_data(cfg,cuts,'Auto')
        for i,clip in enumerate(p['clips'],1):
            r=clip['rally']
            self.assertEqual(r['id'],i)
            self.assertFalse(clip['slowmo'])
            self.assertAlmostEqual(r['duration'],r['finish']-r['serve'])
            self.assertAlmostEqual(clip['end']-clip['start']-r['duration'],.75)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'durations.csv'
            auto_rally.write_csv(p,path)
            with path.open(encoding='utf-8-sig') as stream:
                rows=list(csv.DictReader(stream))
            self.assertEqual(len(rows),2)
            self.assertEqual(float(rows[0]['rally_duration_s']),p['clips'][0]['rally']['duration'])

    def test_short_serve_is_not_rounded_up_to_one_second(self):
        cfg,features=fixture(serves=(10,))
        for signal in features[-3:]:
            signal[24:]=False
        cuts=segment(cfg,features)
        self.assertEqual(len(cuts),1)
        r=auto_rally.project_data(cfg,cuts,'Short')['clips'][0]['rally']
        self.assertGreater(r['duration'],0)
        self.assertLess(r['duration'],1)
        self.assertAlmostEqual(r['duration'],r['finish']-r['serve'])

    def test_no_warmup_no_future_frames(self):
        cfg,features=fixture(40,(0,22))
        cuts=segment(cfg,features)
        self.assertTrue(cuts)
        for cut in cuts:
            self.assertGreaterEqual(cut['start'],92)
            self.assertLessEqual(cut['end'],96)
        cuts[0]['start']=91.9
        with self.assertRaises(ValueError):
            auto_rally.project_data(cfg,cuts,'Auto')

    def test_noise_pass_or_idle_alone_cannot_open_a_point(self):
        cfg,f=fixture(serves=())
        f[-1][:]=True
        f[-2][12:40]=True
        f[-3][12:40]=True
        self.assertEqual(segment(cfg,f),[])
        with self.assertRaises(ValueError):
            auto_rally.project_data(cfg,[],'Auto')

    def test_occlusion_and_silent_video(self):
        cfg,f=fixture(serves=(24,))
        f[-1][:]=False
        f[-2][37:40]=False
        f[-3][37:40]=False
        cuts=segment(cfg,f)
        self.assertEqual(len(cuts),1)
        self.assertGreater(cuts[0]['finish'],96)

    def test_optional_player_zones_survive_swaps(self):
        cfg=dict(corners=[[.35,.6],[.65,.6],[.6,.5],[.4,.5]],
                 players=[[.1,.2,.36,.8],[.64,.2,.9,.8]])
        def person(x):
            return [x-.03,.28,x+.03,.65,.89]+[0]*39
        a,b,c=person(.24),person(.76),person(.5)
        picked=players(cfg,[[c,a,b],[],[b,a,c]])
        self.assertTrue(np.allclose(picked[0],picked[2]))
        self.assertTrue(np.allclose(picked[0,:,0],[.21,.73]))
        self.assertTrue(np.all(picked[1]==0))

    def test_checkpoint_key_respects_source_start_and_region(self):
        with tempfile.TemporaryDirectory() as root:
            video=Path(root)/'video.mp4'
            video.write_bytes(b'test')
            cfg=dict(video=str(video), start=1.,end=62.,fps=50,area=[0,0,1,1])
            key=auto_rally.cache_dir(cfg)
            self.assertEqual(key,auto_rally.cache_dir(dict(cfg,players=[[0,0,.5,1]])))
            self.assertEqual(key,auto_rally.cache_dir(dict(cfg,highlight_seconds=5.5)))
            self.assertEqual(key,auto_rally.cache_dir(dict(cfg,segmentation='experimental')))
            self.assertNotEqual(key,auto_rally.cache_dir(dict(cfg,start=2.)))
            self.assertNotEqual(key,auto_rally.cache_dir(dict(cfg,area=[0,0,.9,1])))
            video.write_bytes(b'changed')
            self.assertNotEqual(key,auto_rally.cache_dir(cfg))

    def test_export_pipeline_preserves_measurements_on_render_error(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            cfg,f=fixture()
            video=root/'source.mp4'
            video.touch()
            job=render.RenderJob('test1234',video,[],.5,0,'','','')
            def fail(child):
                child.error='Test error'
                child.status='error'
            with patch.object(auto_rally,'ROOT',root), patch.object(render,'OUT_DIR',root), \
                 patch.object(auto_rally,'cache_dir',return_value=root), \
                 patch.object(auto_rally,'detect',return_value=segment(cfg,f)), \
                 patch.object(render,'run_job',side_effect=fail),patch.object(auto_rally.ball,'LOCK'):
                projects=root/'projects'
                projects.mkdir()
                auto_rally.run(job,cfg,projects)
                self.assertEqual(job.error,'Test error')
                saved=json.loads((projects/(job.rally_project+'.json')).read_text())
                self.assertEqual(len(saved['clips']),2)
                self.assertTrue((root/'temp'/(job.rally_project+'.csv')).is_file())
                self.assertFalse(list(root.glob('*.csv')))

    def test_short_breaks_do_not_split_trajectory(self):
        self.assertEqual(intervals([True,False,True,False,False,True],1),[(0,3),(5,6)])
