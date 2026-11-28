#!/usr/bin/env python3
"""Confere todos os posts antes de publicar. Sai com erro se algo impedir a publicação.

Verifica: campos obrigatórios, formato x slides, legenda (até 2.200 caracteres, até 30 hashtags),
imagens JPEG com o tamanho certo, e vídeo dos reels (só avisa se faltar).
Uso: python tools/check.py
"""
import json
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
errors, warnings = [], []


def err(pid, msg):
    errors.append(f"{pid}: {msg}")


def warn(pid, msg):
    warnings.append(f"{pid}: {msg}")


def main():
    try:
        from PIL import Image
    except ImportError:
        sys.exit("Instale o Pillow: pip install pillow")
    files = sorted((ROOT / "posts").glob("*/post.json"))
    if not files:
        sys.exit("Nenhum post encontrado em posts/.")
    seen_slots = {}
    for f in files:
        d = f.parent
        try:
            p = json.loads(f.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            err(d.name, f"post.json inválido: {e}")
            continue
        pid = p.get("id", d.name)
        if pid != d.name:
            err(pid, f"o id deve ser igual ao nome da pasta ({d.name})")
        for key in ("id", "date", "format", "caption", "slides"):
            if key not in p:
                err(pid, f"falta o campo '{key}'")
        if "format" not in p or "caption" not in p:
            continue
        try:
            datetime.fromisoformat(f"{p['date']}T{p.get('time', '19:00')}")
        except ValueError:
            err(pid, "data/hora inválida (use AAAA-MM-DD e HH:MM)")
        slot = (p.get("date"), p.get("time", "19:00"))
        if slot in seen_slots:
            err(pid, f"mesma data e hora de {seen_slots[slot]}")
        seen_slots[slot] = pid

        cap = p["caption"]
        if len(cap) > 2200:
            err(pid, f"legenda com {len(cap)} caracteres (máximo 2.200)")
        if len(re.findall(r"#\w+", cap)) > 30:
            err(pid, "mais de 30 hashtags")
        if len(re.findall(r"(?<!\w)@\w+", cap)) > 20:
            err(pid, "mais de 20 menções")

        imgs = sorted(x for x in (d / "slides").glob("*.jpg") if x.name != "cover_reel.jpg")
        fmt = p["format"]
        if fmt == "image" and len(imgs) != 1:
            err(pid, f"imagem única precisa de 1 arquivo (tem {len(imgs)}). Rode python render.py")
        if fmt == "carousel" and not 2 <= len(imgs) <= 10:
            err(pid, f"carrossel precisa de 2 a 10 imagens (tem {len(imgs)}). Rode python render.py")
        if fmt == "reel":
            if not (d / p.get("video", "reel.mp4")).exists():
                warn(pid, f"vídeo ainda não existe ({p.get('video', 'reel.mp4')}); o post não será publicado até gravar")
        if fmt not in ("image", "carousel", "reel"):
            err(pid, f"formato desconhecido: {fmt}")
        for x in imgs:
            try:
                with Image.open(x) as im:
                    if im.format != "JPEG":
                        err(pid, f"{x.name} não é JPEG")
                    if im.size != (1080, 1350):
                        warn(pid, f"{x.name} tem {im.size[0]}x{im.size[1]} (esperado 1080x1350)")
            except Exception as e:
                err(pid, f"{x.name} ilegível: {e}")
    # dm.json (usado pelo Worker de resposta por DM) precisa refletir os posts com campo "dm"
    want = set()
    for f in files:
        try:
            if json.loads(f.read_text(encoding="utf-8")).get("dm"):
                want.add(f.parent.name)
        except Exception:
            pass
    dmf = ROOT / "dm.json"
    have = set(json.loads(dmf.read_text(encoding="utf-8"))) if dmf.exists() else set()
    if want != have:
        err("dm.json", "desatualizado: rode python tools/build_dm.py")
    for w in warnings:
        print("AVISO:", w)
    for e in errors:
        print("ERRO: ", e)
    print(f"{len(files)} post(s) conferido(s): {len(errors)} erro(s), {len(warnings)} aviso(s).")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
