#!/usr/bin/env python3
"""Local server for the relief playground.

    python3 serve.py          then open http://127.0.0.1:8765/

Serves playground/ and adds small endpoints the page uses:
  GET    /api/status          what the shape generator is doing
  POST   /api/shapes          {"seed": 123, "knobs": {...}}: make a new shape (draft, then full quality)
  GET    /api/looks           your saved looks
  POST   /api/looks           {"name": "...", "settings": {...}}: save a look as a preset
  DELETE /api/looks/<name>    remove one of your saved looks
  POST   /api/video/start     begin a video; then POST /api/video/<id>/frame/<n> (JPEG bytes) for each
                              frame and POST /api/video/<id>/finish {"fps": 30, "name": "..."}:
                              ffmpeg makes playground/videos/<name>.mp4 (H.264, for a Live Photo app)
It only listens on this computer (127.0.0.1). Stop it with Ctrl-C.
"""
import json
import os
import random
import re
import shutil
import subprocess
import sys
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent
PLAY = ROOT / 'playground'
USER_LOOKS = PLAY / 'looks-user.json'
VIDEOS = PLAY / 'videos'
FRAMES = ROOT / 'renders' / '.frames'          # temporary, removed once a video is made
FFMPEG = shutil.which('ffmpeg') or '/usr/local/bin/ffmpeg'
PORT = int(os.environ.get('PORT', 8765))

sys.path.insert(0, str(ROOT))
from relief import clean_knobs  # noqa: E402  (same validation the generator uses)

state = {'busy': False, 'name': None, 'phase': '', 'ready': [], 'error': None, 'log': []}
lock = threading.Lock()

HEX = re.compile(r'^#[0-9a-fA-F]{6}$')
NUMBER_KEYS = {'az', 'el', 'ambient', 'diffuse', 'wrap', 'spec', 'shine', 'black', 'white', 'gamma', 'exposure',
               'ground', 'lift', 'cliff', 'bottomDark', 'hueBias', 'hueSharp', 'relief', 'ao'}
COLOUR_KEYS = {'highlight', 'groundTint'}
RAMP_KEYS = {'rampA', 'rampB'}


def clean_look(settings):
    """Keep only known settings with sane types; anything else is dropped."""
    out = {}
    for k, v in (settings or {}).items():
        if k in NUMBER_KEYS and isinstance(v, (int, float)) and abs(v) < 1e4:
            out[k] = float(v)
        elif k in COLOUR_KEYS and isinstance(v, str) and HEX.match(v):
            out[k] = v.lower()
        elif k in RAMP_KEYS and isinstance(v, list) and len(v) == 5 and all(isinstance(c, str) and HEX.match(c) for c in v):
            out[k] = [c.lower() for c in v]
    return out


def read_user_looks():
    try:
        return json.loads(USER_LOOKS.read_text())
    except (FileNotFoundError, ValueError):
        return {}


def write_user_looks(looks):
    tmp = USER_LOOKS.with_suffix('.tmp')
    tmp.write_text(json.dumps(looks, indent=1))
    os.replace(tmp, USER_LOOKS)


def run_job(seed, knobs):
    cmd = [sys.executable, str(ROOT / 'relief.py'), '--new-shape', '--seed', str(seed), '--knobs', json.dumps(knobs)]
    proc = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    for line in proc.stdout:
        line = line.rstrip()
        with lock:
            state['log'] = (state['log'] + [line])[-20:]
            parts = line.split()
            if parts[:1] == ['NAME']:
                state['name'] = parts[1]
            elif parts[:1] == ['PHASE']:
                state['phase'] = parts[1]
            elif parts[:1] == ['READY']:
                state['ready'].append({'name': parts[1], 'quality': parts[2]})
    proc.wait()
    with lock:
        state['busy'] = False
        if proc.returncode == 0:
            state['phase'] = 'done'
        else:
            state['phase'] = 'failed'
            state['error'] = 'the generator stopped: ' + ' | '.join(state['log'][-3:])


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(PLAY), **kwargs)

    def log_message(self, fmt, *args):
        pass

    def end_headers(self):
        if self.path.endswith('.json') or self.path.startswith('/api/') or self.path in ('/', '/index.html'):
            self.send_header('Cache-Control', 'no-store')
        super().end_headers()

    def send_json(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_bytes(self, limit):
        n = int(self.headers.get('Content-Length') or 0)
        if n <= 0 or n > limit:
            raise ValueError('bad size')
        return self.rfile.read(n)

    def video(self):
        m = re.fullmatch(r'/api/video/(start|([0-9a-f]{12})/(frame/(\d{1,4})|finish))', self.path)
        if not m:
            return self.send_json(404, {'error': 'unknown endpoint'})
        if m.group(1) == 'start':
            vid = '%012x' % random.getrandbits(48)
            (FRAMES / vid).mkdir(parents=True, exist_ok=True)
            return self.send_json(200, {'id': vid})
        folder = FRAMES / m.group(2)
        if not folder.is_dir():
            return self.send_json(404, {'error': 'no such video'})
        if m.group(4) is not None:
            try:
                data = self.read_bytes(40_000_000)
            except ValueError:
                return self.send_json(400, {'error': 'bad frame'})
            (folder / f'f_{int(m.group(4)):04d}.jpg').write_bytes(data)
            return self.send_json(200, {'ok': True})
        try:
            body = self.read_json()
        except ValueError:
            return self.send_json(400, {'error': 'could not read the request'})
        fps = body.get('fps', 30)
        fps = int(fps) if isinstance(fps, (int, float)) and 1 <= fps <= 60 else 30
        name = re.sub(r'[^\w\-]+', '-', str(body.get('name', 'relief')))[:80] or 'relief'
        VIDEOS.mkdir(exist_ok=True)
        out = VIDEOS / f'{name}.mp4'
        # 1179 px is odd and H.264 needs even sizes: scale to 1180 (0.08% wider, invisible)
        cmd = [FFMPEG, '-y', '-loglevel', 'error', '-framerate', str(fps), '-i', str(folder / 'f_%04d.jpg'),
               '-vf', 'scale=1180:2556:flags=lanczos:in_range=pc:out_range=tv:out_color_matrix=bt709,format=yuv420p',
               '-c:v', 'libx264', '-preset', 'slow', '-crf', '16', '-color_range', 'tv', '-colorspace', 'bt709',
               '-color_primaries', 'bt709', '-color_trc', 'bt709', '-movflags', '+faststart', str(out)]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            return self.send_json(500, {'error': 'ffmpeg failed: ' + res.stderr[-400:]})
        shutil.rmtree(folder, ignore_errors=True)
        return self.send_json(200, {'url': f'videos/{out.name}', 'path': str(out)})

    def read_json(self):
        n = int(self.headers.get('Content-Length') or 0)
        if n > 200_000:
            raise ValueError('too large')
        return json.loads(self.rfile.read(n) or b'{}')

    def do_GET(self):
        if self.path.startswith('/api/status'):
            with lock:
                return self.send_json(200, state)
        if self.path.startswith('/api/looks'):
            return self.send_json(200, read_user_looks())
        return super().do_GET()

    def do_POST(self):
        if self.path.startswith('/api/video/'):
            return self.video()
        try:
            body = self.read_json()
        except ValueError:
            return self.send_json(400, {'error': 'could not read the request'})
        if self.path == '/api/shapes':
            with lock:
                if state['busy']:
                    return self.send_json(409, {'error': 'already making a shape', 'name': state['name']})
                seed = body.get('seed')
                seed = int(seed) if isinstance(seed, (int, float)) and 0 < seed < 10 ** 9 else random.randint(10, 99999)
                knobs = clean_knobs(body.get('knobs'))
                state.update(busy=True, name=None, phase='starting', error=None, log=[])
            threading.Thread(target=run_job, args=(seed, knobs), daemon=True).start()
            return self.send_json(202, {'seed': seed, 'knobs': knobs})
        if self.path == '/api/looks':
            name = str(body.get('name', '')).strip()
            if not re.fullmatch(r'[\w \-]{1,40}', name):
                return self.send_json(400, {'error': 'use 1-40 letters, numbers, spaces or dashes for the name'})
            settings = clean_look(body.get('settings'))
            if len(settings) < 10:
                return self.send_json(400, {'error': 'those settings look incomplete'})
            looks = read_user_looks()
            looks[name] = settings
            write_user_looks(looks)
            return self.send_json(200, {'saved': name})
        return self.send_json(404, {'error': 'unknown endpoint'})

    def do_DELETE(self):
        if self.path.startswith('/api/looks/'):
            name = unquote(self.path[len('/api/looks/'):])
            looks = read_user_looks()
            if name in looks:
                del looks[name]
                write_user_looks(looks)
                return self.send_json(200, {'deleted': name})
            return self.send_json(404, {'error': 'no such look'})
        return self.send_json(404, {'error': 'unknown endpoint'})


if __name__ == '__main__':
    server = ThreadingHTTPServer(('127.0.0.1', PORT), Handler)
    print(f'Relief playground: http://127.0.0.1:{PORT}/   (Ctrl-C to stop)', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
