"""Optional end-to-end smoke test. Run with the web venv, Chromium and NVENC."""
from contextlib import contextmanager
import json
from pathlib import Path
import socket
import subprocess
import tempfile
import threading
import time
from unittest.mock import patch

import uvicorn
from playwright.sync_api import sync_playwright

from backend import main, render


@contextmanager
def isolated_app(root):
    projects, output, scratch = (root / name for name in ("projects", "output", "temp"))
    for directory in (projects, output, scratch):
        directory.mkdir()
    with (patch.multiple(main, PROJ_DIR=projects, OUT_DIR=output),
          patch.multiple(render, TEMP_DIR=scratch, OUT_DIR=output),
          socket.socket() as sock):
        sock.bind(("127.0.0.1", 0))
        config = uvicorn.Config(main.app, lifespan="off", log_level="warning")
        server = uvicorn.Server(config)
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(.05)
            assert server.started
            yield f"http://127.0.0.1:{sock.getsockname()[1]}"
        finally:
            server.should_exit = True
            thread.join(timeout=10)


def exercise(page, root, base):
    video = root / "sample.mp4"
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                    "testsrc2=size=640x360:rate=30:duration=5", "-c:v", "libx264",
                    "-pix_fmt", "yuv420p", str(video)], check=True)
    for value, expected in [("-64", slice(-64, None)), ("5-11", slice(5, 12)),
                            ("50-", slice(50, None))]:
        part = page.request.get(base + "/api/source-stream", params={"path": video.as_posix()},
                                headers={"Range": "bytes=" + value})
        assert part.status == 206 and part.body() == video.read_bytes()[expected]
    invalid = page.request.get(base + "/api/source-stream", params={"path": video.as_posix()},
                               headers={"Range": "bytes=-0"})
    assert invalid.status == 416
    payload = dict(name="Test", video=video.as_posix(), intro_seconds=0, clips=[
        dict(start=0, end=2, slowmo=False, brightness=10),
        dict(start=2, end=4, slowmo=False, brightness=10,
             rally=dict(id=2, serve=2.2, finish=3.8, duration=1.6, confidence="review",
                        reason="serve", ball_samples=5, audio_onsets=0)),
    ])
    assert page.request.post(base + "/api/projects", data=payload).ok
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(base)
    page.select_option("#projectSelect", "Test")
    page.click("#loadProjectBtn")
    page.click("#reviewShort")
    assert page.input_value("#eventNumber") == "2"
    page.fill("#eventTarget", "1")
    page.click("#moveEvent")
    page.fill("#projectName", "Saved")
    with page.expect_response("**/api/projects"):
        page.keyboard.press("Control+s")
    page.wait_for_selector('#projectSelect option[value="Saved"]', state="attached")
    saved = json.loads((root / "projects/Saved.json").read_text(encoding="utf8"))
    assert saved["clips"][0]["rally"]["duration"] == 1.6
    assert saved["clips"][1]["brightness"] == 10

    def check_export(duration):
        page.wait_for_function("""() => !videoExport.busy &&
            (!$('resultBox').classList.contains('hidden') ||
             $('progressStage').textContent === 'Export failed')""")
        assert page.is_visible("#resultBox"), page.inner_text("#progressMsg")
        result = root / "output" / page.inner_text("#resultFilename")
        assert abs(render.probe_video(result)["duration"] - duration) < .15
        subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", str(result),
                        "-f", "null", "-"], check=True)

    page.click("#renderBtn")
    page.click('#highlightExport [value="clean"]')
    check_export(4)
    # Exercise recovery when the event stream cannot open but the job survives.
    page.route("**/api/progress/*", lambda route: route.fulfill(status=404))
    page.click('#clipsBody tr:first-child [data-act="export"]')
    check_export(2)
    page.unroute("**/api/progress/*")
    page.evaluate("videoExport.exportFullSource()")
    check_export(5)
    assert len(list((root / "output").glob("*.mp4"))) == 3
    assert not errors, errors


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="editor's test ") as folder:
        root = Path(folder)
        with isolated_app(root) as base, sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            try:
                exercise(browser.new_page(viewport={"width": 1500, "height": 900}), root, base)
            finally:
                browser.close()
    print("Editor, project round-trip and three video exports passed.")
