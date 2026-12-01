#!/usr/bin/env python3
"""docs/ 폴더의 문서를 읽어 dist/ 에 블로그 사이트를 만듭니다.
- .md  : 글 페이지로 변환 (맨 위 --- 사이에 title/date/summary/cover(docs 안의 그림 파일 이름만) 를 적을 수 있음)
- .pdf .docx .xlsx .pptx .txt .csv .hwp .hwpx : 파일 그대로 올리고 카드에서 바로 열기/내려받기
- .jpg .png .webp : 같은 이름의 문서가 있으면 카드 그림, 없으면 그림 카드
- 같은 이름의 .jpg/.png/.webp 가 있으면 카드 그림(썸네일)으로 사용
"""
import html, json, re, shutil, datetime, subprocess, unicodedata
from pathlib import Path
import markdown, nh3
from urllib.parse import quote

ROOT = Path(__file__).parent
DOCS, DIST = ROOT / "docs", ROOT / "dist"
cfg = json.loads((ROOT / "site.json").read_text(encoding="utf-8"))
IMG = {".jpg", ".jpeg", ".png", ".webp"}
FILES = {".pdf", ".docx", ".xlsx", ".pptx", ".txt", ".csv", ".hwp", ".hwpx"}

def nfc(t):
    """Mac 의 분해형 한글(ㄱ+ㅣ…)을 완성형으로 바꿉니다."""
    return unicodedata.normalize("NFC", t)
esc = html.escape

CSS = """
:root{--pink:#E0457B;--dark:#2A1F2D;--bg:#FFF6F9;--muted:#9A7C8C;--card:#fff}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--dark);
font-family:"Noto Sans CJK KR","Malgun Gothic","맑은 고딕",system-ui,sans-serif;line-height:1.7}
a{color:var(--pink);text-decoration:none}
header{background:var(--card);border-bottom:1px solid #0001;position:sticky;top:0;z-index:5}
.bar{max-width:1200px;margin:auto;padding:14px 20px;display:flex;gap:20px;align-items:center;flex-wrap:wrap}
.brand{font-size:1.6rem;font-weight:800;color:var(--dark)}.brand small{font-size:.85rem;color:var(--muted);font-weight:400;margin-left:10px}
nav{margin-left:auto;display:flex;gap:18px}nav a{color:var(--dark);font-weight:600}
#q{padding:9px 14px;border:1px solid #0002;border-radius:20px;background:var(--bg);color:var(--dark);min-width:180px}
main{max-width:1200px;margin:28px auto;padding:0 20px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:24px}
.card{background:var(--card);border-radius:14px;overflow:hidden;box-shadow:0 2px 10px #0001;display:flex;flex-direction:column;color:var(--dark)}
.card:hover{box-shadow:0 6px 18px #E0457B33}
.thumb{aspect-ratio:16/9;background:linear-gradient(135deg,var(--pink),#2A1F2D);display:flex;align-items:center;justify-content:center;color:#fff;font-size:3rem;font-weight:800}
.thumb img{width:100%;height:100%;object-fit:cover}
.body{padding:16px 18px}.body h3{margin:0 0 8px;font-size:1.05rem;line-height:1.45}
.meta{color:var(--muted);font-size:.9rem}.tag{background:var(--pink);color:#fff;border-radius:6px;padding:1px 8px;font-size:.78rem;margin-right:8px}
article{background:var(--card);padding:28px 32px;border-radius:14px;max-width:820px;margin:auto}
article h1{color:var(--pink)}article img{max-width:100%}article pre{background:#2A1F2D;color:#fff;padding:14px;border-radius:8px;overflow:auto}
article table{border-collapse:collapse}article td,article th{border:1px solid #0002;padding:6px 10px}article th{background:#FFF6F9;color:#2A1F2D}
footer{text-align:center;color:var(--muted);padding:30px 0}.hide{display:none}
"""

def parse_md(text):
    meta, body = {}, text
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.S)
    if m:
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1); meta[k.strip()] = v.strip()
        body = text[m.end():]
    return meta, body

ALLOWED = set(nh3.ALLOWED_TAGS) | {"h1","h2","h3","h4","h5","h6","table","thead","tbody","tr","th","td","pre","code","img","p","br","hr","ul","ol","li","blockquote","em","strong","a"}
def safe_html(h):
    # 스크립트·on* 속성·javascript: 주소를 걸러 냅니다
    return nh3.clean(h, tags=ALLOWED, attributes={"a": {"href", "title"}, "img": {"src", "alt", "title"}, "code": {"class"}, "h1": {"id"}, "h2": {"id"}, "h3": {"id"}, "h4": {"id"}}, url_schemes={"http", "https", "mailto"}, link_rel="noopener noreferrer")

USED = {}   # dist/files 안 이름 → 원본 경로
COVER_USED = set()   # 카드 그림으로 쓴 그림 파일

def put(src):
    """파일을 dist/files 로 복사하고 쓴 이름을 돌려줍니다. 이름이 겹치면 -2, -3 을 붙입니다."""
    base = nfc(src.name)
    out, n = base, 2
    while out in USED and USED[out] != src:
        out = f"{Path(base).stem}-{n}{Path(base).suffix}"; n += 1
    if out != base:
        print(f"주의: 이름이 겹쳐 {base} → {out} 로 올렸습니다")
    USED[out] = src
    shutil.copy(src, DIST / "files" / out)
    return out

def safe_cover(name):
    """front-matter cover 는 docs/ 안의 그림 파일 이름만 받습니다(바깥 주소·경로 이동 차단)."""
    if not name or ":" in name or "/" in name or "\\" in name or name.startswith("."):
        return None
    name = nfc(name)
    for f in DOCS.iterdir():
        if nfc(f.name) == name and f.suffix.lower() in IMG and f.is_file():
            COVER_USED.add(f)
            return "files/" + quote(put(f))
    return None

def mdate(p):
    """올린 날짜(git 기록)를 우선 쓰고, 없으면 파일 수정 시각을 씁니다. (날짜, 정렬용 시각)"""
    try:
        t = subprocess.run(["git", "log", "-1", "--format=%cI", "--", str(p)], cwd=ROOT,
                           capture_output=True, text=True, timeout=20).stdout.strip()
        if t:
            return t[:10], t
    except Exception:
        pass
    d = datetime.datetime.fromtimestamp(p.stat().st_mtime)
    return d.date().isoformat(), d.isoformat()

def layout(title, content, depth=0):
    pre = "../" * depth
    menu = "".join(f'<a href="{pre}{esc(m["href"])}">{esc(m["name"])}</a>' for m in cfg["menu"])
    search = '<input id="q" placeholder="검색" aria-label="검색">' if depth == 0 else ""
    js = """<script>const q=document.getElementById('q');if(q)q.addEventListener('input',()=>{const v=q.value.normalize('NFC').toLowerCase();
document.querySelectorAll('.card').forEach(c=>c.classList.toggle('hide',!c.dataset.s.includes(v)))})</script>"""
    return f"""<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(title)}</title>
<link rel="stylesheet" href="{pre}style.css"></head><body>
<header><div class="bar"><a class="brand" href="{pre}index.html">{esc(cfg['title'])}<small>{esc(cfg['subtitle'])}</small></a>
{search}<nav>{menu}</nav></div></header><main>{content}</main>
<footer>{esc(cfg['footer'])}</footer>{js}</body></html>"""

def main():
    USED.clear(); COVER_USED.clear()
    if DIST.exists(): shutil.rmtree(DIST)
    (DIST / "posts").mkdir(parents=True); (DIST / "files").mkdir()
    (DIST / "style.css").write_text(CSS, encoding="utf-8")
    DOCS.mkdir(exist_ok=True)
    imgs = {nfc(p.stem): p for p in DOCS.iterdir() if p.suffix.lower() in IMG}
    items = []
    for p in sorted(DOCS.iterdir()):
        ext = p.suffix.lower()
        cover = None
        stem = nfc(p.stem)
        if (ext == ".md" or ext in FILES) and stem in imgs:
            COVER_USED.add(imgs[stem])
            cover = "files/" + quote(put(imgs[stem]))
        if ext == ".md":
            meta, body = parse_md(p.read_text(encoding="utf-8"))
            title = nfc(meta.get("title") or stem)
            date, when = (meta["date"], meta["date"]) if meta.get("date") else mdate(p)
            slug = re.sub(r"[^\w\-]+", "-", stem).strip("-") or "post"
            while (DIST / "posts" / f"{slug}.html").exists(): slug += "-2"
            (DIST / "posts" / f"{slug}.html").write_text(layout(title,
                f'<article><h1>{esc(title)}</h1><p class="meta">{esc(date)}</p>'
                + safe_html(markdown.markdown(body, extensions=["extra", "fenced_code", "toc"])) + "</article>", 1), encoding="utf-8")
            items.append(dict(title=title, date=date, when=when, href=f"posts/{quote(slug)}.html", tag="글",
                              summary=nfc(meta.get("summary", "")), cover=safe_cover(meta.get("cover")) or cover))
        elif ext in FILES:
            fname = put(p)
            date, when = mdate(p)
            items.append(dict(title=stem, date=date, when=when, href="files/" + quote(fname),
                              tag=ext[1:].upper(), summary="", cover=cover))
    # 짝이 없는 그림 파일은 그림 카드로 보여 줍니다(눌러서 크게 보기)
    for q in sorted(imgs.values()):
        if q not in COVER_USED:
            date, when = mdate(q)
            name = put(q)
            items.append(dict(title=nfc(q.stem), date=date, when=when, href="files/" + quote(name),
                              tag="그림", summary="", cover="files/" + quote(name)))
    items.sort(key=lambda x: x["when"], reverse=True)
    cards = []
    for it in items:
        thumb = (f'<img src="{esc(it["cover"])}" alt="" loading="lazy">' if it["cover"]
                 else esc(it["title"][:1]))
        s = (it["title"] + it["summary"]).lower()
        cards.append(f'<a class="card" href="{esc(it["href"])}" data-s="{esc(s)}">'
            f'<div class="thumb">{thumb}</div><div class="body"><h3>{esc(it["title"])}</h3>'
            f'<div class="meta"><span class="tag">{esc(it["tag"])}</span>{esc(it["date"])}</div></div></a>')
    empty = '' if cards else '<p class="meta">아직 문서가 없습니다. docs/ 폴더에 파일을 넣어 주세요.</p>'
    (DIST / "index.html").write_text(layout(cfg["title"], f'<div class="grid">{"".join(cards)}</div>{empty}'), encoding="utf-8")
    (DIST / ".nojekyll").write_text("")
    print(f"완료: 문서 {len(items)}개 → {DIST}")

if __name__ == "__main__":
    main()
