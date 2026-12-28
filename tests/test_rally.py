"""Auto Rally unit tests use synthetic timelines, no model, GPU or footage."""
import csv
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from backend import auto_rally, ball, render
from tracking.rally import intervals, players, segment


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


class TrackedHighlightTests(unittest.TestCase):
    def setUp(self):
        self.job = render.RenderJob('track', Path('source.mp4'), [], .5, 0, '', '', '', out_height=720)
        self.clips = [render.Clip(i, i+1, False, self.job.video_path, brightness=20,
                                  color={'gamma':1.1}) for i in (0, 2, 4)]
        self.clean = render.RenderJob('track', self.job.video_path, self.clips, .5, 0, '', '', '',
                                      highlight_basename='Highlight_over_5s', highlight_indices=[0,2],
                                      out_height=720, cancel=self.job.cancel)
        self.cfg = dict(video='source.mp4', ball_track={'width':8}, area=(0.,0.,.9,1.),
                        corners=[(.2,.45),(.7,.45),(.7,.65),(.2,.65)], end=10.)
        self.data = {'points':[[.1,.2,.5,1,0],[.2,.3,.5,1,0]]}

    def finish(self, child):
        child.status = 'done'
        if child.highlight_basename:
            child.output_file = 'Full.mp4'
            child.highlight_file = 'Highlight.mp4' if child.highlight_indices else ''
        else:
            child.output_file = child.output_basename+'.mp4'

    def export(self):
        selected = [self.clips[i] for i in self.clean.highlight_indices]
        with patch.object(render, 'run_job', side_effect=self.finish) as render_job:
            auto_rally.export_videos(self.job, self.clean, selected, self.cfg, 'Full + Highlight', 78)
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
        self.cfg['tracked_only'] = True
        self.clean.highlight_basename = ''
        self.clean.highlight_indices = []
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

    def test_tracked_only_analysis_keeps_full_rallies(self):
        self.cfg['tracked_only'] = True
        self.clean.highlight_indices = []
        with patch.object(ball, 'track_ranges', return_value=['a']), patch.object(
                ball, 'load', return_value=self.data), patch.object(render, 'run_job', side_effect=self.finish) as export:
            auto_rally.export_videos(self.job, self.clean, self.clips[:1], self.cfg, 'Full + Highlight', 78)
        self.assertEqual(self.job.status, 'done', self.job.error)
        self.assertEqual(export.call_count, 2)
        self.assertEqual(self.job.output_file, 'Full.mp4')
        self.assertFalse(self.job.highlight_file)
        self.assertTrue(self.job.tracked_highlight_file)

    def test_no_qualifiers_skip_tracking(self):
        self.clean.highlight_indices = []
        with patch.object(ball, 'track_ranges') as track:
            self.assertEqual(self.export().call_count, 1)
        track.assert_not_called()
        self.assertEqual(self.job.status, 'done')
        self.assertFalse(self.job.tracked_highlight_file)

    def test_tracking_failure_preserves_clean_exports(self):
        with patch.object(ball, 'track_ranges', return_value=[None,None]):
            self.assertEqual(self.export().call_count, 1)
        self.assertEqual(self.job.status, 'error')
        self.assertIn('No reliable ball track', self.job.error)
        self.assertEqual((self.job.output_file,self.job.highlight_file), ('Full.mp4','Highlight.mp4'))
        self.assertFalse(self.job.tracked_highlight_file)
        self.assertFalse(ball.LOCK.locked())

    def test_cancel_during_tracking_releases_lock_and_keeps_clean_files(self):
        def cancel(*args):
            self.job.cancel.set()
            raise RuntimeError('Tracking cancelled')
        with patch.object(ball, 'track_ranges', side_effect=cancel):
            self.assertEqual(self.export().call_count, 1)
        self.assertEqual(self.job.status, 'cancelled')
        self.assertEqual(self.job.highlight_file, 'Highlight.mp4')
        self.assertFalse(self.job.tracked_highlight_file)
        self.assertFalse(ball.LOCK.locked())


class RallyTests(unittest.TestCase):
    def test_brightness_survives_project_and_dual_export(self):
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
            self.assertEqual(child.highlight_indices,[0,1])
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
