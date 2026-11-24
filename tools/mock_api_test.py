#!/usr/bin/env python3
"""Teste local do publicador contra uma API SIMULADA (não envia nada ao Instagram).
Copia o projeto para uma pasta temporária, sobe um servidor falso e roda publish.py nos 3 formatos.
Uso: python tools/mock_api_test.py
"""
import json, os, shutil, subprocess, sys, tempfile, threading
from http.server import BaseHTTPRequestHandler, HTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from functools import partial

ROOT = Path(__file__).resolve().parent.parent
calls = []

class Mock(BaseHTTPRequestHandler):
    n = 0
    def log_message(self, *a): pass
    def _send(self, obj):
        b = json.dumps(obj).encode(); self.send_response(200)
        self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        u = urlparse(self.path); q = parse_qs(u.query)
        assert q.get("access_token") == ["TOKEN_FALSO"], "token ausente"
        calls.append(("GET", u.path, {k: v[0] for k, v in q.items() if k != "access_token"}))
        if u.path.endswith("/media") and "caption" in q.get("fields", [""])[0]: return self._send({"data": []})
        if "status_code" in q.get("fields", [""])[0]: return self._send({"status_code": "FINISHED"})
        self._send({"permalink": "https://www.instagram.com/p/FAKE/"})
    def do_POST(self):
        body = parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode())
        assert body.get("access_token") == ["TOKEN_FALSO"], "token ausente"
        calls.append(("POST", urlparse(self.path).path, {k: v[0] for k, v in body.items() if k != "access_token"}))
        Mock.n += 1
        self._send({"id": f"id{Mock.n}"})

def serve(handler, port):
    s = HTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s

def main():
    tmp = Path(tempfile.mkdtemp())
    proj = tmp / "p"
    shutil.copytree(ROOT, proj, ignore=shutil.ignore_patterns(".git", "out", "__pycache__"))
    reel_dir = proj / "posts" / "2026-11-30_3-tarefas-para-delegar"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=360x640:d=1",
                    "-pix_fmt", "yuv420p", str(reel_dir / "reel.mp4")], check=True)
    (proj / "state").mkdir(exist_ok=True)
    (proj / "state" / "published.json").write_text("{}")
    serve(Mock, 18081)
    serve(partial(SimpleHTTPRequestHandler, directory=str(proj)), 18082)
    env = dict(os.environ, IG_ACCESS_TOKEN="TOKEN_FALSO", IG_API_BASE="http://127.0.0.1:18081",
               MEDIA_BASE_URL="http://127.0.0.1:18082")
    ok = True
    for pid in ("2026-11-27_ia-como-professor", "2026-11-25_5-erros-de-prompt", "2026-11-30_3-tarefas-para-delegar"):
        r = subprocess.run([sys.executable, str(proj / "publisher" / "publish.py"), "--only", pid],
                           env=env, capture_output=True, text=True)
        print(f"--- {pid}: saída {r.returncode}"); print(r.stdout.strip()[-300:], r.stderr.strip()[-300:])
        ok &= r.returncode == 0
    state = json.loads((proj / "state" / "published.json").read_text())
    print("estado:", list(state))
    posts = [c for c in calls if c[0] == "POST" and c[1].endswith("/media")]
    kinds = [("CAROUSEL" if c[2].get("media_type") == "CAROUSEL" else "REELS" if c[2].get("media_type") == "REELS"
              else "item" if c[2].get("is_carousel_item") else "imagem") for c in posts]
    print("containers criados:", kinds)
    pubs = [c for c in calls if c[1].endswith("/media_publish")]
    ok &= len(pubs) == 3 and kinds.count("item") == 7 and "CAROUSEL" in kinds and "REELS" in kinds and len(state) == 3
    reel = next(c for c in posts if c[2].get("media_type") == "REELS")
    ok &= reel[2].get("share_to_feed") == "true" and reel[2].get("cover_url", "").endswith("cover_reel.jpg")
    shutil.rmtree(tmp, ignore_errors=True)
    print("RESULTADO:", "OK" if ok else "FALHOU"); sys.exit(0 if ok else 1)

if __name__ == "__main__":
    main()
