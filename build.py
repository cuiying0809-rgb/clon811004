#!/usr/bin/env python3
"""docs/ 폴더의 문서를 읽어 dist/ 에 블로그 사이트를 만듭니다.
- .md  : 글 페이지로 변환 (맨 위 --- 사이에 title/date/summary/cover(docs 안의 그림 파일 이름만) 를 적을 수 있음)
- .pdf .docx .xlsx .pptx .txt .csv .hwp .hwpx : 파일 그대로 올리고 카드에서 바로 열기/내려받기
- .jpg .png .webp : 같은 이름의 문서가 있으면 카드 그림, 없으면 그림 카드
- 같은 이름의 .jpg/.png/.webp 가 있으면 카드 그림(썸네일)으로 사용
"""
import html, json, os, re, shutil, sys, datetime, subprocess, unicodedata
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
    m = re.match(r"^\s*---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|$)", text, re.S)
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


import hashlib

WARN = []   # 건너뛴 파일·주의 사항(빌드 끝에 한꺼번에 알려 줍니다)
def one_line(msg):
    """파일 이름에 줄바꿈·'::' 가 있어도 Actions 명령으로 읽히지 않게 한 줄로 만듭니다."""
    msg = re.sub(r"[\r\n\u2028\u2029\x00-\x1f]+", " ", str(msg))
    return msg.replace("::", ": :")

def warn(msg):
    msg = one_line(msg)
    WARN.append(msg); print("주의:", msg)
    if os.environ.get("GITHUB_ACTIONS"):
        safe = msg.replace("%", "%25")
        print(f"::warning title=문서 확인 필요::{safe}")

OUT = {}    # 원본 파일 경로 → dist/files 안 이름
NAMES = {}  # nfc(원본 이름) → dist/files 안 이름 (글 속 링크 연결용)
TAKEN = {}  # dist/files 안 이름 → 원본 경로

def put(src):
    """파일을 dist/files 로 복사하고 쓴 이름을 돌려줍니다. 이름이 겹치면 -2, -3 을 붙입니다."""
    if src in OUT: return OUT[src]
    base = nfc(src.name)
    out, n = base, 2
    while out in TAKEN and TAKEN[out] != src:
        out = f"{Path(base).stem}-{n}{Path(base).suffix}"; n += 1
    if out != base:
        warn(f"이름이 겹쳐 {base} → {out} 로 올렸습니다")
    TAKEN[out] = src; OUT[src] = out; NAMES.setdefault(base, out)
    shutil.copy(src, DIST / "files" / out)
    return out

COMMON_S = set("的一是不了在人有我他这中大来上国个到说们为子和你地出道也时年得就那要下以生会自着去之过家学对可她里后小么心多天而能好都然没日于起还发成事只作当想看文无开手十用主行方又如前所本见经头面公同三已老从动两长知民样现分将外但身些与高意进把法此实回二理美点月明其种声全工话儿者向情部正名定女问力机给等几很业最间新什写相应关世界容内今")
COMMON_T = set("的一是不了在人有我他們中大來上國個到說為子和你地出道也時年得就那要下以生會自著去之過家學對可她裡後小麼心多天而能好都然沒日於起還發成事只作當想看文無開手十用主行方又如前所本見經頭面公同三已老從動兩長知民樣現分將外但身些與高意進把法此實回二理美點月明其種聲全工話兒者向情部正名定女問力機給等幾很業最間新什寫相應關世界容內今體繁")

COMMON_S |= set("购物清单学习软件电脑工作生活系统管理数据网络公司产品服务市场经济社会发展问题研究方法技术信息开发使用提供需要通过进行可以已经重要主要不同相关实现支持内容文章笔记计划目标总结报告项目资料文件图片视频音乐游戏朋友家庭孩子老师同学医院学校银行时间今天明天昨天早晚午春夏秋冬东南北左右后外低短快慢少旧坏吃喝买卖钱书读写听说看问答爱喜欢谢请对不起再见欢迎祝福平安神圣经爷耶稣基督教会信仰祷告赞美")
COMMON_T |= set("購物清單學習軟體電腦工作生活系統管理數據網絡公司產品服務市場經濟社會發展問題研究方法技術資訊開發使用提供需要通過進行可以已經重要主要不同相關實現支持內容文章筆記計劃目標總結報告項目資料文件圖片影片音樂遊戲朋友家庭孩子老師同學醫院學校銀行時間今天明天昨天早晚午春夏秋冬東南北左右後外低短快慢少舊壞吃喝買賣錢書讀寫聽說看問答愛喜歡謝請對不起再見歡迎祝福平安神聖經爺耶穌基督教會信仰禱告讚美")
COMMON_K = set("이다의에는가를은로한하고도시지서기자대인그들나수것있어보리사아면과전정제공주여일년선상경부소동고만데중국위성유행원용문장재세개발신조간관계목록말씀오늘안녕요라마바차카타파거너러머버우유으오구누두루무스추쿠투푸후해게네레메베페헤내래매배새애채캐태패론본분산생석소속송식신실심악알암압액야약양언얼업연열영예온올와완왕외운울음응임입작잔잠저적절점존종좌죄죽준즉증직진질집착참창처천철첨청체초총최축출충취측치친칠침택토통특판팔편평포표품풍피필학할함합항행향허현형혜호혼홍화확환활황회획효후훈휴흑흥희")

def _score(text, enc):
    """그 인코딩으로 읽었을 때 글자가 그 나라 글처럼 보이는 정도(0~1)."""
    letters = [c for c in text if ord(c) > 127 and unicodedata.category(c).startswith("L")]
    if not letters: return 0.0
    n = len(letters)
    if enc == "cp949":
        hangul = sum(0xAC00 <= ord(c) <= 0xD7A3 for c in letters) / n
        if hangul < 0.9: return 0.0          # 한국어 글은 거의 전부 한글(한자 몇 개만 섞임)
        return sum(c in COMMON_K for c in letters) / n
    if enc == "gb18030":
        return sum(c in COMMON_S for c in letters) / n
    if enc == "big5":
        return sum(c in COMMON_T for c in letters) / n
    if enc == "shift_jis":
        half = sum(0xFF61 <= ord(c) <= 0xFF9F for c in letters)
        if half / n > 0.2: return 0.0
        kana = sum(0x3040 <= ord(c) <= 0x30FF for c in letters)
        kanji = sum(c in COMMON_S or c in COMMON_T for c in letters)
        return (kana + 0.3 * kanji) / n
    return 0.0

def _scores(raw):
    out = {}
    for enc in ("cp949", "gb18030", "big5", "shift_jis"):
        try:
            out[enc] = _score(raw.decode(enc), enc)
        except UnicodeDecodeError:
            pass
    return out

def _odd_utf8(text):
    """짧은 중국어(GBK)가 우연히 올바른 UTF-8 이라 키릴·그리스 글자로 읽힌 경우를 알아봅니다."""
    letters = [c for c in text if unicodedata.category(c).startswith("L")]
    return 0 < len(letters) <= 8 and all(0x0370 <= ord(c) <= 0x04FF or 0x00C0 <= ord(c) <= 0x02AF for c in letters)

def read_text_any(p):
    """글(.md)을 읽습니다. UTF-8 우선, 아니면 UTF-16·CP949·GBK·Big5·Shift-JIS 중 글자가 가장 그럴듯한 것을 고릅니다.
    판별이 안 되면 깨진 글을 공개하지 않도록 오류를 내서 그 글을 건너뜁니다."""
    raw = p.read_bytes()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    if raw.count(b"\x00") > len(raw) // 4:          # BOM 없는 UTF-16
        enc = "utf-16-le" if raw[1::2].count(b"\x00") > raw[0::2].count(b"\x00") else "utf-16-be"
        return raw.decode(enc)
    try:
        text = raw.decode("utf-8-sig")
        if _odd_utf8(text) and len(raw) < 80:
            sc = _scores(raw)
            alt = max(sc.items(), key=lambda kv: kv[1]) if sc else (None, 0.0)
            if alt[0] and alt[1] >= 0.6:
                warn(f"{nfc(p.name)}: 짧은 글이라 UTF-8 이 아니라 {alt[0]} 로 읽었습니다. UTF-8 로 저장하는 것을 권합니다")
                return raw.decode(alt[0])
        return text
    except UnicodeDecodeError:
        pass
    scores = _scores(raw)
    best_enc, best = (max(scores.items(), key=lambda kv: kv[1]) if scores else (None, 0.0))
    others = sorted((v for k, v in scores.items() if k != best_enc), reverse=True)
    second = others[0] if others else 0.0
    if best_enc and best >= 0.3 and best - second >= 0.15:
        warn(f"{nfc(p.name)}: UTF-8 이 아니라 {best_enc} 로 읽었습니다(확신 {best:.0%}). 글 모양이 이상하면 UTF-8 로 다시 저장해 주세요")
        return raw.decode(best_enc)
    raise ValueError("글자 형식(인코딩)을 알 수 없어 깨진 글을 공개하지 않으려고 건너뜀 — UTF-8 로 저장해 다시 올려 주세요")

def first_glyph(t):
    """카드 그림칸에 쓸 첫 '보이는 글자 한 개'(이모지·국기·결합 문자까지 한 덩어리로)."""
    t = nfc(t)
    i = 0
    while i < len(t) and unicodedata.category(t[i]) in ("Cf", "Cc", "Zs", "Zl", "Zp", "Mn", "Me", "Ps", "Pi", "Po", "Pd", "Pc"):
        i += 1
    if i >= len(t): return "·"
    j = i + 1
    if 0x1F1E6 <= ord(t[i]) <= 0x1F1FF and j < len(t) and 0x1F1E6 <= ord(t[j]) <= 0x1F1FF:
        j += 1                                   # 국기(글자 두 개가 한 쌍)
    while j < len(t):
        c = t[j]
        if unicodedata.category(c) in ("Mn", "Me", "Mc") or c in "︎️" or 0x1F3FB <= ord(c) <= 0x1F3FF:
            j += 1                               # 결합 문자·이모지 꾸밈
        elif 0xE0020 <= ord(c) <= 0xE007F:
            j += 1                               # 영국·스코틀랜드 국기의 태그 문자
        elif c == "‍" and j + 1 < len(t):
            j += 2                               # 이모지 이어붙이기(가족 등)
        else:
            break
    return t[i:j]

def is_junk(name):
    """워드·편집기·운영체제가 만드는 임시 파일(올리지 않고, 빈 사이트 판정에도 세지 않음)."""
    n = nfc(name)
    return n.startswith(("~$", ".~lock.", "._")) or n.casefold() in (".ds_store", "thumbs.db", "desktop.ini")

def clean_value(v):
    return nfc((v or "").strip().strip("\"'").strip())

def valid_date(v):
    try:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v): return False
        datetime.date.fromisoformat(v); return True
    except Exception:
        return False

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

def slug_of(p):
    """글 주소는 그 글의 이름만으로 정해집니다(다른 파일이 늘어도 바뀌지 않음). 너무 길면 줄이고 해시를 붙입니다."""
    stem, full = nfc(p.stem), nfc(p.name)
    clean = re.sub(r"[^\w\-]+", "-", stem).strip("-")
    lossy = (not clean) or clean != stem or p.suffix != ".md"
    if len(clean.encode("utf-8")) > 100:
        while len(clean.encode("utf-8")) > 100: clean = clean[:-1]
        lossy = True
    if lossy:
        clean = (clean + "-" if clean else "post-") + hashlib.sha1(full.encode("utf-8")).hexdigest()[:6]
    return clean

POSTS = {}   # nfc(원본 이름).casefold() → 글 주소 이름
ATTR = re.compile(r'\b(href|src)="([^"]*)"')
def link_files(page_html):
    """글 속 상대 링크(그림·문서 이름)를 dist/files 의 실제 파일로 연결합니다. 코드 블록 글자는 링크가 아니라 건드리지 않습니다."""
    from urllib.parse import unquote
    lower = {k.casefold(): v for k, v in NAMES.items()}
    def fix(m):
        val = html.unescape(m.group(2))
        if re.match(r"^([a-z][a-z0-9+.\-]*:|/|#|\.\./)", val, re.I): return m.group(0)
        path, sep, frag = val.partition("#")
        path = path.split("?")[0]
        if path.startswith("./"): path = path[2:]
        key = nfc(unquote(path)).casefold()
        if key in POSTS:
            return f'{m.group(1)}="{html.escape(quote(POSTS[key]) + ".html")}{sep}{html.escape(frag)}"'
        name = lower.get(key)
        if not name: return m.group(0)
        return f'{m.group(1)}="{html.escape("../files/" + quote(name))}{sep}{html.escape(frag)}"'
    parts = re.split(r"(<pre\b.*?</pre>|<code\b.*?</code>)", page_html, flags=re.S | re.I)
    return "".join(seg if i % 2 else ATTR.sub(fix, seg) for i, seg in enumerate(parts))

def safe_cover(name, used=None):
    """front-matter cover 는 docs/ 안의 그림 파일 이름만 받습니다(바깥 주소·경로 이동 차단)."""
    name = clean_value(name)
    if not name or ":" in name or "/" in name or "\\" in name or name.startswith("."):
        return None
    for f in DOCS.iterdir():
        if nfc(f.name) == name and f.suffix.lower() in IMG and f.is_file() and not f.is_symlink():
            if used is not None: used.append(f)
            return "files/" + quote(put(f))
    return None

COVER_USED = set()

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
    for d in (WARN, ): d.clear()
    OUT.clear(); NAMES.clear(); TAKEN.clear(); COVER_USED.clear(); POSTS.clear()
    if DIST.exists(): shutil.rmtree(DIST)
    (DIST / "posts").mkdir(parents=True); (DIST / "files").mkdir()
    (DIST / "style.css").write_text(CSS, encoding="utf-8")
    DOCS.mkdir(exist_ok=True)
    # 1) 올릴 수 있는 일반 파일만 모읍니다(폴더·바로가기·깨진 링크·지원 안 하는 형식은 알리고 건너뜀)
    entries = []
    for p in sorted(DOCS.iterdir(), key=lambda q: nfc(q.name)):
        ext = p.suffix.lower()
        if is_junk(p.name):
            continue                                  # 워드·편집기·운영체제가 만드는 임시 파일
        if p.is_symlink() or not p.is_file():
            warn(f"{nfc(p.name)}: 폴더·바로가기라 건너뜀(docs 바로 아래의 파일만 올라갑니다)"); continue
        if ext == ".md" or ext in FILES or ext in IMG:
            entries.append(p)
        else:
            warn(f"{nfc(p.name)}: 지원하지 않는 형식({ext or '확장자 없음'})이라 건너뜀")
    # 2) 파일을 먼저 모두 복사해 두면 글 속 링크·그림이 어디서든 연결됩니다
    for p in entries:
        if p.suffix.lower() != ".md": put(p)
    for p in entries:
        if p.suffix.lower() == ".md": POSTS[nfc(p.name).casefold()] = slug_of(p)
    imgs = {}
    for p in entries:
        if p.suffix.lower() in IMG: imgs.setdefault(nfc(p.stem), p)
    items = []
    for p in entries:
        ext, stem = p.suffix.lower(), nfc(p.stem)
        try:
            cover, used = None, []
            if (ext == ".md" or ext in FILES) and stem in imgs:
                used.append(imgs[stem]); cover = "files/" + quote(put(imgs[stem]))
            if ext == ".md":
                meta, body = parse_md(read_text_any(p))
                title = clean_value(meta.get("title")) or stem
                d = clean_value(meta.get("date"))
                if d and valid_date(d): date, when = d, d
                else:
                    if d: warn(f"{nfc(p.name)}: date 값 '{d}' 이 날짜 형식이 아니라 올린 날짜를 씁니다")
                    date, when = mdate(p)
                used2 = []
                chosen = safe_cover(meta.get("cover"), used2)
                slug = slug_of(p)
                while (DIST / "posts" / f"{slug}.html").exists(): slug += "-2"
                (DIST / "posts" / f"{slug}.html").write_text(layout(title,
                    f'<article><h1>{esc(title)}</h1><p class="meta">{esc(date)}</p>'
                    + link_files(safe_html(markdown.markdown(body, extensions=["extra", "fenced_code", "toc"], extension_configs={"toc": {"slugify": lambda v, sep: re.sub(r"[^\w\-]+", sep, v).strip(sep)}}))) + "</article>", 1), encoding="utf-8")
                items.append(dict(title=title, date=date, when=when, href=f"posts/{quote(slug)}.html", tag="글",
                                  summary=clean_value(meta.get("summary")), cover=chosen or cover))
                COVER_USED.update(used2 if chosen else used)
            elif ext in FILES:
                date, when = mdate(p)
                items.append(dict(title=stem, date=date, when=when, href="files/" + quote(OUT[p]),
                                  tag=ext[1:].upper(), summary="", cover=cover))
                COVER_USED.update(used)
        except Exception as e:   # 문서 하나가 문제여도 사이트 전체는 만듭니다
            warn(f"{nfc(p.name)}: 처리 중 오류로 건너뜀 ({type(e).__name__}: {e})")
    # 짝이 없는 그림 파일은 그림 카드로 보여 줍니다(눌러서 크게 보기)
    for q in entries:
        if q.suffix.lower() in IMG and q not in COVER_USED:
            date, when = mdate(q)
            items.append(dict(title=nfc(q.stem), date=date, when=when, href="files/" + quote(OUT[q]),
                              tag="그림", summary="", cover="files/" + quote(OUT[q])))
    items.sort(key=lambda x: (x["when"], x["title"]), reverse=True)
    cards = []
    for it in items:
        thumb = (f'<img src="{esc(it["cover"])}" alt="" loading="lazy">' if it["cover"]
                 else esc(first_glyph(it["title"])))
        s = nfc(it["title"] + " " + it["summary"]).lower()
        cards.append(f'<a class="card" href="{esc(it["href"])}" data-s="{esc(s)}">'
            f'<div class="thumb">{thumb}</div><div class="body"><h3>{esc(it["title"])}</h3>'
            f'<div class="meta"><span class="tag">{esc(it["tag"])}</span>{esc(it["date"])}</div></div></a>')
    empty = '' if cards else '<p class="meta">아직 문서가 없습니다. docs/ 폴더에 파일을 넣어 주세요.</p>'
    (DIST / "index.html").write_text(layout(cfg["title"], f'<div class="grid">{"".join(cards)}</div>{empty}'), encoding="utf-8")
    (DIST / ".nojekyll").write_text("")
    st = "".join(f"<li>{esc(w)}</li>" for w in WARN) or "<li>문제 없음</li>"
    (DIST / "status.html").write_text(layout("빌드 상태", f"<article><h1>빌드 상태</h1><p class=\"meta\">건너뛰었거나 확인이 필요한 문서 목록입니다.</p><ul>{st}</ul></article>"), encoding="utf-8")
    print(f"완료: 카드 {len(items)}개 → {DIST}" + (f" (주의 {len(WARN)}건: 위 '주의' 줄을 확인하세요)" if WARN else ""))

if __name__ == "__main__":
    main()
    if DOCS.exists() and not (DIST / "index.html").read_text(encoding="utf-8").count('class="card"') and any(
            q.is_file() and not q.is_symlink() and not is_junk(q.name) and q.suffix.lower() in FILES | IMG | {".md"} for q in DOCS.iterdir()):
        print("오류: 올릴 문서가 있는데 카드가 하나도 만들어지지 않아 빈 사이트를 올리지 않도록 멈춥니다."); sys.exit(1)
