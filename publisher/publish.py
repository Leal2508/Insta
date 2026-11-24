#!/usr/bin/env python3
"""Publica no Instagram o(s) post(s) do dia usando a Instagram API (login do Instagram).

Fluxo oficial: cria o container de mídia -> aguarda ficar pronto -> media_publish.
Só usa a biblioteca padrão do Python.

Variáveis de ambiente:
  IG_ACCESS_TOKEN   token de acesso de longa duração (obrigatório, exceto em --dry-run)
  IG_USER_ID        id da conta profissional (opcional; padrão "me")
  MEDIA_BASE_URL    endereço PÚBLICO onde a pasta posts/ está hospedada, sem barra final.
                    Ex.: https://raw.githubusercontent.com/SEU_USUARIO/SEU_REPO/main
  IG_API_VERSION    versão da API (padrão v25.0)
  DRY_RUN=1         equivale a --dry-run
  PUBLISH_ONLY=id   equivale a --only id

Códigos de saída: 0 = ok (ou nada para publicar hoje); 1 = erro; 2 = há post do dia que não pôde ser
publicado (ex.: reel sem vídeo). O código 2 faz o workflow falhar de propósito, para você ser avisado.
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
POSTS = ROOT / "posts"
STATE = ROOT / "state" / "published.json"
TZ = ZoneInfo("America/Sao_Paulo")
API_VERSION = os.environ.get("IG_API_VERSION", "v25.0")
# Login do Instagram (padrão): graph.instagram.com. Token de usuário do sistema da BM: defina
# IG_API_BASE=https://graph.facebook.com/v25.0 (e IG_USER_ID é obrigatório).
BASE = os.environ.get("IG_API_BASE") or f"https://graph.instagram.com/{API_VERSION}"


def log(msg):
    print(f"[{datetime.now(TZ):%Y-%m-%d %H:%M:%S}] {msg}", flush=True)


# ----------------------------------------------------------------------------- estado
def load_state():
    if STATE.exists():
        return json.loads(STATE.read_text(encoding="utf-8"))
    return {}


def save_state(state):
    STATE.parent.mkdir(exist_ok=True)
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


# ----------------------------------------------------------------------------- API
class ApiError(RuntimeError):
    pass


def api(method, path, params=None):
    token = os.environ["IG_ACCESS_TOKEN"]
    params = dict(params or {})
    url = f"{BASE}/{path.lstrip('/')}"
    if method == "GET":
        params["access_token"] = token
        req = urllib.request.Request(f"{url}?{urllib.parse.urlencode(params)}")
    else:
        params["access_token"] = token
        req = urllib.request.Request(url, data=urllib.parse.urlencode(params).encode(), method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        try:
            err = json.loads(body).get("error", {})
            body = f"{err.get('message')} (code {err.get('code')}, subcode {err.get('error_subcode')})"
        except Exception:
            pass
        raise ApiError(f"{method} {path} -> HTTP {e.code}: {body}") from None


def wait_ready(container_id, timeout, step):
    waited = 0
    while True:
        info = api("GET", container_id, {"fields": "status_code,status"})
        code = info.get("status_code")
        if code == "FINISHED":
            return
        if code in ("ERROR", "EXPIRED"):
            raise ApiError(f"container {container_id} terminou com {code}: {info.get('status')}")
        if waited >= timeout:
            raise ApiError(f"container {container_id} não ficou pronto em {timeout}s (último status: {code})")
        time.sleep(step)
        waited += step


def media_check(url, kind):
    """Confere se a URL é pública e tem o tipo certo (a Meta baixa o arquivo do seu servidor)."""
    want = "image/jpeg" if kind == "image" else "video/"
    last = None
    for attempt in range(6):  # o CDN do GitHub pode levar alguns minutos para enxergar o commit novo
        try:
            req = urllib.request.Request(url, method="HEAD")
            with urllib.request.urlopen(req, timeout=30) as r:
                ctype = r.headers.get("Content-Type", "")
                if r.status == 200 and ctype.startswith(want):
                    return
                last = f"status {r.status}, content-type {ctype}"
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}"
        except Exception as e:  # rede
            last = str(e)
        time.sleep(20)
    raise ApiError(f"mídia não acessível publicamente: {url} ({last})")


# ----------------------------------------------------------------------------- posts
def media_url(post_id, rel):
    base = os.environ.get("MEDIA_BASE_URL", "https://exemplo.invalid").rstrip("/")
    return f"{base}/posts/{urllib.parse.quote(post_id)}/{urllib.parse.quote(rel)}"


def slide_files(post_dir):
    return sorted(p for p in (post_dir / "slides").glob("*.jpg") if p.name != "cover_reel.jpg")


def load_posts():
    posts = []
    for f in sorted(POSTS.glob("*/post.json")):
        data = json.loads(f.read_text(encoding="utf-8"))
        data["_dir"] = f.parent
        posts.append(data)
    return posts


def due_posts(posts, state, only=None, catch_up=False):
    now = datetime.now(TZ)
    out = []
    for p in posts:
        if only:
            if p["id"] == only:
                out.append(p)
            continue
        if p["id"] in state:
            continue
        when = datetime.fromisoformat(f"{p['date']}T{p.get('time', '19:00')}").replace(tzinfo=TZ)
        if when <= now and (catch_up or when.date() == now.date()):
            out.append(p)
    return out


def already_on_instagram(post, user):
    """Trava de segurança contra duplicar: compara a legenda com os últimos posts da conta."""
    try:
        recent = api("GET", f"{user}/media", {"fields": "caption", "limit": 12}).get("data", [])
    except ApiError as e:
        log(f"aviso: não consegui conferir posts recentes ({e})")
        return None
    cap = post["caption"].strip()
    for m in recent:
        if (m.get("caption") or "").strip() == cap:
            return m.get("id")
    return None


def create_container(user, params):
    res = api("POST", f"{user}/media", params)
    return res["id"]


def publish_image(post, user):
    f = slide_files(post["_dir"])[0]
    url = media_url(post["id"], f"slides/{f.name}")
    media_check(url, "image")
    params = {"image_url": url, "caption": post["caption"]}
    if post.get("ai_generated"):
        params["is_ai_generated"] = "true"
    cid = create_container(user, params)
    wait_ready(cid, timeout=120, step=5)
    return api("POST", f"{user}/media_publish", {"creation_id": cid})["id"]


def publish_carousel(post, user):
    files = slide_files(post["_dir"])
    if not 2 <= len(files) <= 10:
        raise ApiError(f"carrossel precisa de 2 a 10 imagens (tem {len(files)})")
    children = []
    for f in files:
        url = media_url(post["id"], f"slides/{f.name}")
        media_check(url, "image")
        children.append(create_container(user, {"image_url": url, "is_carousel_item": "true"}))
    for c in children:
        wait_ready(c, timeout=120, step=5)
    params = {"media_type": "CAROUSEL", "children": ",".join(children), "caption": post["caption"]}
    if post.get("ai_generated"):
        params["is_ai_generated"] = "true"  # no carrossel, só no container do carrossel
    cid = create_container(user, params)
    wait_ready(cid, timeout=180, step=5)
    return api("POST", f"{user}/media_publish", {"creation_id": cid})["id"]


def publish_reel(post, user):
    video = post["_dir"] / post.get("video", "reel.mp4")
    url = media_url(post["id"], video.name)
    media_check(url, "video")
    params = {"media_type": "REELS", "video_url": url, "caption": post["caption"], "share_to_feed": "true"}
    cover = post["_dir"] / "slides" / "cover_reel.jpg"
    if cover.exists():
        params["cover_url"] = media_url(post["id"], "slides/cover_reel.jpg")
    if post.get("ai_generated"):
        params["is_ai_generated"] = "true"
    cid = create_container(user, params)
    wait_ready(cid, timeout=600, step=15)
    return api("POST", f"{user}/media_publish", {"creation_id": cid})["id"]


def plan(post):
    """Descreve o que seria enviado (usado no dry-run) e devolve problemas que impedem publicar."""
    problems = []
    fmt = post["format"]
    lines = [f"  formato: {fmt} | pilar: {post.get('pillar')} | data: {post['date']} {post.get('time', '19:00')}"]
    if fmt in ("image", "carousel"):
        files = slide_files(post["_dir"])
        if not files:
            problems.append("sem imagens renderizadas (rode python render.py)")
        for f in files:
            lines.append(f"  imagem: {media_url(post['id'], 'slides/' + f.name)}")
    elif fmt == "reel":
        video = post["_dir"] / post.get("video", "reel.mp4")
        if not video.exists():
            problems.append(f"vídeo ausente: grave e salve como {video.relative_to(ROOT)}")
        lines.append(f"  vídeo: {media_url(post['id'], video.name)}")
    lines.append(f"  legenda ({len(post['caption'])} caracteres): {post['caption'][:90].replace(chr(10), ' ')}...")
    if post.get("ai_generated"):
        lines.append("  rótulo de IA: ligado")
    return "\n".join(lines), problems


PUBLISHERS = {"image": publish_image, "carousel": publish_carousel, "reel": publish_reel}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="só mostra o que seria publicado")
    ap.add_argument("--only", help="id de um post específico (ignora data e hora)")
    ap.add_argument("--catch-up", action="store_true", help="inclui posts de dias anteriores ainda não publicados")
    args = ap.parse_args()
    dry = args.dry_run or os.environ.get("DRY_RUN") in ("1", "true", "True")
    only = args.only or os.environ.get("PUBLISH_ONLY") or None

    state = load_state()
    posts = load_posts()
    todo = due_posts(posts, state, only=only, catch_up=args.catch_up)
    if not todo:
        log("Nada para publicar agora.")
        return 0

    if not dry:
        for var in ("IG_ACCESS_TOKEN", "MEDIA_BASE_URL"):
            if not os.environ.get(var):
                log(f"ERRO: variável {var} não definida.")
                return 1
    user = os.environ.get("IG_USER_ID") or "me"
    if user == "me" and "graph.facebook.com" in BASE:
        log("ERRO: com graph.facebook.com defina IG_USER_ID (id numérico da conta do Instagram).")
        return 1
    exit_code = 0

    for post in todo:
        log(f"Post {post['id']}")
        description, problems = plan(post)
        print(description)
        if problems:
            for pr in problems:
                log(f"PROBLEMA: {pr}")
            exit_code = max(exit_code, 2)
            continue
        if dry:
            log("dry-run: nada foi enviado.")
            continue
        try:
            dup = already_on_instagram(post, user)
            if dup:
                log(f"Já existe no Instagram um post com esta legenda (id {dup}). Marcando como publicado.")
                state[post["id"]] = {"media_id": dup, "note": "já existia", "at": datetime.now(TZ).isoformat()}
                save_state(state)
                continue
            media_id = PUBLISHERS[post["format"]](post, user)
            permalink = None
            try:
                permalink = api("GET", media_id, {"fields": "permalink"}).get("permalink")
            except ApiError:
                pass
            state[post["id"]] = {"media_id": media_id, "permalink": permalink, "at": datetime.now(TZ).isoformat()}
            save_state(state)
            log(f"PUBLICADO: {permalink or media_id}")
        except (ApiError, KeyError) as e:
            log(f"ERRO ao publicar {post['id']}: {e}")
            exit_code = 1
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
