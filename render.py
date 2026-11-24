#!/usr/bin/env python3
"""Renderiza os slides (HTML -> JPEG) de cada post em posts/<id>/post.json.

Uso:
  python render.py                 # renderiza todos os posts
  python render.py 2026-11-25_x    # renderiza um post (id ou pasta)
  python render.py --sheet         # também gera contact sheets em out/

Saída: posts/<id>/slides/01.jpg, 02.jpg ... (JPEG, único formato aceito pela API do Instagram)
Requer: pip install playwright pillow && playwright install chromium
"""
import html
import json
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BRAND = ROOT / "brand"
FEED = (1080, 1350)
REEL = (1080, 1920)

CSS = """
@font-face{font-family:'Poppins';font-weight:400;src:url('fonts/Poppins-Regular.ttf')}
@font-face{font-family:'Poppins';font-weight:500;src:url('fonts/Poppins-Medium.ttf')}
@font-face{font-family:'Poppins';font-weight:700;src:url('fonts/Poppins-Bold.ttf')}
@font-face{font-family:'Inter';font-weight:400;src:url('fonts/Inter-Regular.otf')}
@font-face{font-family:'Inter';font-weight:500;src:url('fonts/Inter-Medium.otf')}
@font-face{font-family:'Inter';font-weight:600;src:url('fonts/Inter-SemiBold.otf')}
@font-face{font-family:'Inter';font-weight:700;src:url('fonts/Inter-Bold.otf')}
:root{
  --navy:#0B1220;       /* 60% fundo */
  --surface:#131C31;    /* 60% (variação do fundo) */
  --offwhite:#F3F0E8;   /* 30% apoio */
  --muted:#AEB8CC;      /* 30% apoio secundário */
  --amber:#F5A623;      /* 10% destaque */
}
*{box-sizing:border-box;margin:0;padding:0}
html,body{width:__W__px;height:__H__px;background:var(--navy);overflow:hidden}
body{font-family:'Inter',sans-serif;color:var(--offwhite);position:relative}
.bg{position:absolute;inset:0;
  background:
    radial-gradient(900px 700px at 100% 0%, rgba(245,166,35,.10), transparent 60%),
    radial-gradient(rgba(243,240,232,.07) 2px, transparent 2.5px) 0 0/54px 54px,
    var(--navy)}
.wrap{position:absolute;inset:0;padding:84px 84px 150px 84px;display:flex;flex-direction:column}
.kicker{display:inline-flex;align-self:flex-start;border:2.5px solid var(--amber);color:var(--amber);
  font-weight:600;font-size:26px;letter-spacing:.14em;text-transform:uppercase;padding:12px 26px;border-radius:999px}
h1,h2{font-family:'Poppins',sans-serif;font-weight:700;letter-spacing:-.02em;color:var(--offwhite)}
em{font-style:normal;color:var(--amber)}
.sub{color:var(--muted);font-weight:500}
.footer{position:absolute;left:84px;right:84px;bottom:56px;display:flex;justify-content:space-between;
  align-items:center;font-size:27px;color:var(--muted);font-weight:500}
.bar{position:absolute;left:0;bottom:0;height:8px;background:var(--amber)}
.avatar{border-radius:50%;object-fit:cover;border:5px solid var(--amber)}
.who{display:flex;align-items:center;gap:24px}
.who b{display:block;color:var(--offwhite);font-size:34px;font-weight:600}
.who span{display:block;color:var(--muted);font-size:27px;font-weight:500}
.arrow{color:var(--amber);font-weight:700;font-size:34px;display:flex;align-items:center;gap:14px}
.card{border-radius:36px;padding:48px 52px}
.card.bad{background:var(--surface);border:2.5px solid rgba(174,184,204,.35)}
.card.good{background:var(--offwhite);color:var(--navy)}
.label{display:inline-block;font-weight:700;font-size:23px;letter-spacing:.13em;text-transform:uppercase;margin-bottom:20px}
.card.bad .label{color:var(--muted)}
.card.good .label{background:var(--amber);color:var(--navy);padding:8px 18px;border-radius:999px}
.hl{background:rgba(245,166,35,.38);border-radius:8px;padding:0 5px;font-weight:700}
.main{flex:1;display:flex;flex-direction:column;justify-content:center}
"""


def esc(text: str) -> str:
    return html.escape(text, quote=False)


def rich(text: str, amber=True, brackets=False) -> str:
    """*palavra* -> destaque âmbar; [campo] -> destaque de placeholder; \n -> <br>."""
    t = esc(text)
    if amber:
        t = re.sub(r"\*(.+?)\*", r"<em>\1</em>", t)
    if brackets:
        t = re.sub(r"\[(.+?)\]", r"<span class='hl'>[\1]</span>", t)
    return t.replace("\n", "<br>")


def fit(text: str, steps):
    """steps = [(max_chars, px), ...] em ordem crescente; devolve o px do primeiro que serve."""
    n = len(re.sub(r"[*\[\]]", "", text))
    for limit, px in steps:
        if n <= limit:
            return px
    return steps[-1][1]


CHECK = ("<svg width='54' height='54' viewBox='0 0 54 54'><circle cx='27' cy='27' r='27' fill='#F5A623'/>"
         "<path d='M15 28l8 8 17-18' stroke='#0B1220' stroke-width='6' fill='none' stroke-linecap='round' "
         "stroke-linejoin='round'/></svg>")
ARROW = ("<svg width='46' height='28' viewBox='0 0 46 28'><path d='M2 14h38M28 3l12 11-12 11' stroke='#F5A623' "
         "stroke-width='5' fill='none' stroke-linecap='round' stroke-linejoin='round'/></svg>")


def footer(idx, total, handle):
    pct = idx / total * 100
    return (f"<div class='footer'><span>{esc(handle)}</span><span>{idx} / {total}</span></div>"
            f"<div class='bar' style='width:{pct:.1f}%'></div>")


def who(handle, name="Felipe Leal", size=112):
    return (f"<div class='who'><img class='avatar' src='felipe.jpg' width='{size}' height='{size}'>"
            f"<div><b>{esc(name)}</b><span>{esc(handle)}</span></div></div>")


def slide_cover(s, i, n, b):
    px = fit(s["title"], [(34, 118), (52, 104), (72, 90), (999, 78)])
    return f"""<div class='bg'></div><div class='wrap' style='padding-bottom:84px'>
      <div class='kicker'>{esc(s.get('kicker', ''))}</div>
      <div style='flex:1;display:flex;flex-direction:column;justify-content:center'>
        <h1 style='font-size:{px}px;line-height:1.06'>{rich(s['title'])}</h1>
        <p class='sub' style='font-size:40px;line-height:1.35;margin-top:40px;max-width:900px'>{rich(s.get('sub', ''), amber=False)}</p>
      </div>
      <div style='display:flex;justify-content:space-between;align-items:center'>
        {who(b['handle'])}<div class='arrow'>Arraste {ARROW}</div></div></div>"""


def slide_compare(s, i, n, b):
    return f"""<div class='bg'></div><div class='wrap'>
      <div class='kicker'>{esc(s.get('kicker', ''))}</div>
      <div class='main'>
      <h2 style='font-size:{fit(s['title'], [(26, 96), (999, 80)])}px;line-height:1.08;margin:0 0 46px'>{rich(s['title'])}</h2>
      <div class='card bad'><div class='label'>{esc(s.get('bad_label', 'Em vez de'))}</div>
        <p style='font-size:{fit(s['bad'], [(50, 48), (999, 42)])}px;line-height:1.36;color:var(--muted);font-weight:500'>{rich(s['bad'], amber=False)}</p></div>
      <div style='height:28px'></div>
      <div class='card good'><div class='label'>{esc(s.get('good_label', 'Tente'))}</div>
        <p style='font-size:{fit(s['good'], [(90, 50), (130, 46), (999, 42)])}px;line-height:1.36;font-weight:600'>{rich(s['good'], amber=False)}</p></div>
      </div></div>{footer(i, n, b['handle'])}"""


def slide_step(s, i, n, b):
    call = ""
    if s.get("callout"):
        call = (f"<div class='card' style='background:var(--surface);border-left:10px solid var(--amber);"
                f"border-radius:12px 36px 36px 12px;margin-top:54px'><p style='font-size:40px;line-height:1.4;"
                f"font-weight:500'>{rich(s['callout'], amber=True)}</p></div>")
    return f"""<div class='bg'></div><div class='wrap'><div class='main'>
      <div style='font-family:Poppins;font-weight:700;font-size:170px;line-height:1;color:var(--amber)'>{esc(s.get('number', ''))}</div>
      <h2 style='font-size:{fit(s['title'], [(24, 96), (40, 82), (999, 70)])}px;line-height:1.07;margin:20px 0 40px'>{rich(s['title'])}</h2>
      <p style='font-size:{fit(s['body'], [(120, 52), (200, 47), (999, 42)])}px;line-height:1.42;color:rgba(243,240,232,.92);font-weight:500'>{rich(s['body'])}</p>
      {call}</div></div>{footer(i, n, b['handle'])}"""


def slide_prompt(s, i, n, b):
    body = s["text"]
    px = fit(body, [(260, 42), (380, 38), (520, 36), (999, 32)])
    note = s.get("note", "Troque o que está entre [colchetes] pelo seu caso.")
    return f"""<div class='bg'></div><div class='wrap'>
      <div class='kicker'>{esc(s.get('kicker', 'Prompt pronto'))}</div>
      <div class='main'>
      <h2 style='font-size:{fit(s.get('title', ''), [(30, 78), (999, 64)])}px;line-height:1.08;margin:0 0 38px'>{rich(s.get('title', 'Copie e cole'))}</h2>
      <div class='card good' style='padding:54px 58px'>
        <p style='font-size:{px}px;line-height:1.46;font-weight:500'>{rich(body, amber=False, brackets=True)}</p></div>
      <p class='sub' style='font-size:31px;margin-top:32px'>{esc(note)}</p></div></div>{footer(i, n, b['handle'])}"""


def slide_list(s, i, n, b):
    rows = "".join(
        f"<div style='display:flex;gap:32px;align-items:flex-start;margin-bottom:46px'>"
        f"<div style='flex:none;margin-top:6px'>{CHECK}</div>"
        f"<p style='font-size:{fit(' '.join(s['items']), [(150, 52), (260, 48), (999, 42)])}px;line-height:1.35;font-weight:500'>{rich(t)}</p></div>"
        for t in s["items"])
    return f"""<div class='bg'></div><div class='wrap'>
      <div class='kicker'>{esc(s.get('kicker', ''))}</div>
      <div class='main'>
      <h2 style='font-size:{fit(s['title'], [(26, 90), (999, 76)])}px;line-height:1.08;margin:0 0 60px'>{rich(s['title'])}</h2>
      {rows}</div></div>{footer(i, n, b['handle'])}"""


def slide_cta(s, i, n, b):
    promo = ""
    if s.get("promo"):
        promo = (f"<div class='card' style='background:var(--offwhite);color:var(--navy);display:flex;gap:36px;"
                 f"align-items:center;margin-top:46px;padding:34px 40px'>"
                 f"<img src='ebook-capa.png' width='190' height='190' style='border-radius:18px;flex:none'>"
                 f"<p style='font-size:34px;line-height:1.35;font-weight:600'>{rich(s['promo'], amber=False)}</p></div>")
    return f"""<div class='bg'></div><div class='wrap' style='padding-bottom:84px'>
      <div style='flex:1;display:flex;flex-direction:column;justify-content:center'>
        <h1 style='font-size:{fit(s['title'], [(30, 100), (999, 84)])}px;line-height:1.07'>{rich(s['title'])}</h1>
        <p class='sub' style='font-size:40px;line-height:1.38;margin-top:38px'>{rich(s.get('sub', ''), amber=False)}</p>
        {promo}</div>
      <div style='display:flex;justify-content:space-between;align-items:center'>{who(b['handle'])}
        <div class='arrow' style='font-size:30px'>Siga para mais</div></div></div>"""


def slide_quote(s, i, n, b):
    prompt = ""
    if s.get("prompt"):
        prompt = (f"<div class='card good' style='margin-top:48px;padding:44px 50px'>"
                  f"<div class='label'>{esc(s.get('prompt_label', 'Prompt'))}</div>"
                  f"<p style='font-size:{fit(s['prompt'], [(150, 40), (999, 35)])}px;line-height:1.45;font-weight:500'>"
                  f"{rich(s['prompt'], amber=False, brackets=True)}</p></div>")
    return f"""<div class='bg'></div><div class='wrap' style='padding-bottom:84px'>
      <div class='kicker'>{esc(s.get('kicker', ''))}</div>
      <div style='flex:1;display:flex;flex-direction:column;justify-content:center'>
        <h1 style='font-size:{fit(s['title'], [(40, 108), (60, 94), (999, 82)])}px;line-height:1.08'>{rich(s['title'])}</h1>
        {prompt}</div>
      <div style='display:flex;justify-content:space-between;align-items:center'>{who(b['handle'], size=96)}
        <div class='arrow' style='font-size:28px'>Salve para usar depois</div></div></div>"""


def slide_reelcover(s, i, n, b):
    return f"""<div class='bg'></div><div class='wrap' style='padding:0 84px;align-items:center;justify-content:center;text-align:center'>
      <img class='avatar' src='felipe.jpg' width='330' height='330' style='margin-bottom:60px'>
      <div class='kicker' style='align-self:center'>{esc(s.get('kicker', ''))}</div>
      <h1 style='font-size:{fit(s['title'], [(40, 104), (999, 90)])}px;line-height:1.08;margin-top:40px'>{rich(s['title'])}</h1>
      <p class='sub' style='font-size:40px;margin-top:36px'>{esc(s.get('sub', ''))}</p></div>"""


TYPES = {"cover": slide_cover, "compare": slide_compare, "step": slide_step, "prompt": slide_prompt,
         "list": slide_list, "cta": slide_cta, "quote": slide_quote, "reelcover": slide_reelcover}


def build_html(slide, idx, total, brand, size):
    body = TYPES[slide["type"]](slide, idx, total, brand)
    css = CSS.replace("__W__", str(size[0])).replace("__H__", str(size[1]))
    return f"<!doctype html><html lang='pt-BR'><meta charset='utf-8'><style>{css}</style><body>{body}</body></html>"


def render_post(post_dir: Path, pw_page, brand):
    post = json.loads((post_dir / "post.json").read_text(encoding="utf-8"))
    slides = post.get("slides", [])
    out = post_dir / "slides"
    out.mkdir(exist_ok=True)
    for old in out.glob("*.jpg"):
        old.unlink()
    files = []
    total = len(slides)
    for idx, s in enumerate(slides, 1):
        size = REEL if s["type"] == "reelcover" else FEED
        pw_page.set_viewport_size({"width": size[0], "height": size[1]})
        tmp = BRAND / f"_tmp_{post_dir.name}_{idx}.html"
        tmp.write_text(build_html(s, idx, total, brand, size), encoding="utf-8")
        try:
            pw_page.goto(tmp.as_uri())
            pw_page.wait_for_load_state("networkidle")
            pw_page.evaluate("document.fonts.ready")
            name = "cover_reel.jpg" if s["type"] == "reelcover" else f"{idx:02d}.jpg"
            target = out / name
            pw_page.screenshot(path=str(target), type="jpeg", quality=92)
            files.append(target)
        finally:
            tmp.unlink(missing_ok=True)
    return files


def contact_sheet(files, dest: Path):
    from PIL import Image
    thumbs = [Image.open(f).convert("RGB") for f in files]
    w = 360
    thumbs = [t.resize((w, int(t.height * w / t.width))) for t in thumbs]
    cols = min(4, len(thumbs))
    rows = (len(thumbs) + cols - 1) // cols
    h = max(t.height for t in thumbs)
    sheet = Image.new("RGB", (cols * (w + 12) + 12, rows * (h + 12) + 12), (30, 30, 34))
    for k, t in enumerate(thumbs):
        sheet.paste(t, (12 + (k % cols) * (w + 12), 12 + (k // cols) * (h + 12)))
    dest.parent.mkdir(exist_ok=True)
    sheet.save(dest, quality=90)


def main(argv):
    from playwright.sync_api import sync_playwright
    brand = json.loads((BRAND / "brand.json").read_text(encoding="utf-8"))
    want_sheet = "--sheet" in argv
    ids = [a for a in argv if not a.startswith("--")]
    dirs = sorted(p.parent for p in (ROOT / "posts").glob("*/post.json"))
    if ids:
        dirs = [d for d in dirs if d.name in {Path(i).name for i in ids}]
    if not dirs:
        sys.exit("Nenhum post encontrado.")
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(device_scale_factor=1)
        for d in dirs:
            files = render_post(d, page, brand)
            print(f"{d.name}: {len(files)} imagem(ns)")
            if want_sheet:
                contact_sheet(files, ROOT / "out" / f"{d.name}.jpg")
        browser.close()


if __name__ == "__main__":
    main(sys.argv[1:])
