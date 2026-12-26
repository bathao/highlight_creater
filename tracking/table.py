"""Optional local table selection. The returned box describes the table, not the flight area."""
import base64
import json
import os
import subprocess
import time
import urllib.request
import urllib.error
from contextlib import contextmanager
import cv2


@contextmanager
def ollama():
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def call(port, path, data=None):
        req = urllib.request.Request(f'http://127.0.0.1:{port}/api/{path}',
                                     data=json.dumps(data).encode() if data else None,
                                     headers={'Content-Type': 'application/json'})
        with client.open(req, timeout=90 if data else 2) as resp:
            return json.load(resp)

    process = None
    try:
        for port in (11434, 11483):
            try:
                call(port, 'version')
                break
            except OSError:
                pass
        else:
            process = subprocess.Popen(['ollama', 'serve'], stdout=subprocess.DEVNULL,
                                       stderr=subprocess.DEVNULL, env=dict(os.environ,
                                       OLLAMA_HOST=f'127.0.0.1:{port}', OLLAMA_NO_CLOUD='1'),
                                       creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            for _ in range(20):
                time.sleep(.5)
                if process.poll() is not None:
                    raise RuntimeError('Ollama did not start')
                try:
                    call(port, 'version')
                    break
                except OSError:
                    continue
        yield lambda data: call(port, 'chat', data)
    finally:
        if process:
            process.terminate()
            process.wait()


def locate(frame):
    image = base64.b64encode(cv2.imencode('.jpg', frame)[1]).decode()
    with ollama() as generate:
        reply = generate(dict(model='qwen3-vl:8b', stream=False, format='json', keep_alive=0,
            options=dict(temperature=0, num_predict=768, num_ctx=4096),
            messages=[dict(role='user',images=[image],
            content='Locate the center ping pong table. Output just one JSON bounding box '
                    '{"bbox_2d":[x1,y1,x2,y2]} in 0-1000 coordinates.')]))
    box = json.loads(reply['message']['content'])['bbox_2d']
    x, y, r, b = [round(float(i) / 1000, 4) for i in box]
    if not (0 <= x < r <= 1 and 0 <= y < b <= 1 and .09 < r-x < .95 and .02 < b-y < .65):
        raise ValueError('Implausible table box')
    return [x, y, r, b]
