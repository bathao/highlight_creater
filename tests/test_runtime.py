"""Regression checks for file publication and worker lifecycles. No GPU needed."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch

from backend import render, storage
from backend.worker_process import run_worker


class PublicationTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def test_project_is_intact_after_collision_or_failed_save(self):
        path = self.root / "edit.json"
        original = {"player1": "Thành"}
        storage.write_project(path, original)
        with self.assertRaises(FileExistsError):
            storage.write_project(path, {})
        with self.assertRaises(ValueError):
            storage.write_project(path, {"bad": float("nan")}, overwrite=True)
        self.assertEqual(json.loads(path.read_text(encoding="utf8")), original)
        storage.write_project(path, {}, overwrite=True)
        self.assertEqual(json.loads(path.read_text(encoding="utf8")), {})
        self.assertEqual(list(self.root.iterdir()), [path])

    def test_concurrent_exports_preserve_every_result(self):
        target = self.root / "Highlight.mp4"
        target.write_bytes(b"previous")

        def publish(i):
            staged = self.root / f"job{i}.tmp"
            staged.write_bytes(bytes([i]))
            return storage.publish_video(staged, target)

        with ThreadPoolExecutor(max_workers=4) as pool:
            paths = list(pool.map(publish, range(4)))
        self.assertEqual(target.read_bytes(), b"previous")
        self.assertEqual([p.read_bytes() for p in paths], [bytes([i]) for i in range(4)])
        self.assertEqual(len(list(self.root.iterdir())), 5)

    def test_partial_concat_never_appears_as_a_finished_video(self):
        out = self.root / "output"
        out.mkdir()
        job = render.RenderJob("sample", self.root / "video.mp4",
                               [render.Clip(0, 1, False), render.Clip(2, 3, False)],
                               .5, 0, "", "", "")

        def interrupted(segments, target, *args, **kwargs):
            target.write_bytes(b"partial")
            raise RuntimeError("interrupted")

        info = dict(width=1280, height=720, fps=50, has_audio=False)
        with (patch.object(render, "OUT_DIR", out), patch.object(render, "TEMP_DIR", self.root),
              patch.object(render, "probe_video", return_value=info),
              patch.object(render, "render_real"),
              patch.object(render, "concat_segments", side_effect=interrupted)):
            render.run_job(job)
        self.assertEqual(job.error, "interrupted")
        self.assertEqual(job.output_file, "")
        self.assertFalse(list(out.iterdir()))
        self.assertFalse(list(self.root.glob("sample_*")))

    def test_concat_quotes_apostrophes_in_paths(self):
        with patch.object(render, "TEMP_DIR", self.root):
            path = render._concat_list([Path("Sam's folder/clip.mp4")], "job")
        self.assertEqual(path.read_text(encoding="utf8").strip(), r"file 'Sam'\''s folder/clip.mp4'")


class WorkerTests(unittest.TestCase):
    def run_script(self, script, update, on_range=None, cancel=None):
        run_worker([sys.executable, "-u", "-c", script], Path.cwd(),
                   cancel or threading.Event(), update, on_range=on_range, failure="failed")

    def test_progress_ranges_and_unstructured_logs(self):
        events = []
        self.run_script("""print('diagnostic')
print('[25, "started"]')
print('{"completed_range": 0}')
print('[100, "done"]')""", lambda *args: events.append(args), events.append)
        self.assertEqual(events, [(25, "started"), 0, (100, "done")])

    def test_worker_failure_includes_diagnostics(self):
        with self.assertRaisesRegex(RuntimeError, "missing file"):
            self.run_script("print('missing file'); raise SystemExit(2)", print)

    def test_progress_callback_failure_reaches_caller(self):
        def fail(*args):
            raise ValueError("invalid range")

        with self.assertRaisesRegex(ValueError, "invalid range"):
            self.run_script("""print('[25, "running"]')""", fail)

    def test_cancel_during_progress_stops_only_the_test_worker(self):
        cancel = threading.Event()
        with self.assertRaisesRegex(RuntimeError, "Cancelled"):
            self.run_script("""import time
print('[1, "started"]')
time.sleep(5)""", lambda *_: cancel.set(), cancel=cancel)

    def test_render_cancel_does_not_need_a_progress_line(self):
        cancel = threading.Event()
        timer = threading.Timer(.2, cancel.set)
        timer.start()
        self.addCleanup(timer.cancel)
        with self.assertRaisesRegex(RuntimeError, "Cancelled"):
            render._run_ffmpeg([sys.executable, "-c", "import time; time.sleep(5)"],
                               5, self.fail, cancel)
