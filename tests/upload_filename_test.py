#!/usr/bin/env python3
"""업로드 파일 이름·형식 시험 v2. 사용: python3 upload_filename_test.py <build.py·site.json 이 든 폴더>
임시 폴더(git 저장소)에 시험 문서를 만들고 → 빌드 → 로컬 서버로 카드 링크를 실제로 열어 → 숫자로 보고합니다.
원본 폴더는 건드리지 않습니다. 모두 통과하면 종료 코드 0, 하나라도 실패하면 1(자동 배포가 이 결과로 멈춥니다)."""
import sys, os, re, shutil, tempfile, threading, subprocess, unicodedata, html, json, http.server, socketserver, time, datetime
from urllib.parse import urljoin
from urllib.request import urlopen
from pathlib import Path

SRC = Path(sys.argv[1]).resolve()
T = Path(tempfile.mkdtemp(prefix="blogtest_"))
for f in ("build.py", "site.json", "requirements.txt"):
    shutil.copy(SRC / f, T / f)
D = T / "docs"; D.mkdir()
nfd = lambda s: unicodedata.normalize("NFD", s)
nfc = lambda s: unicodedata.normalize("NFC", s)
expect_card, expect_none, res = {}, [], []
extra_cards = 0   # 글·그림 카드 등 파일이 아닌 카드 수

def safe(m):
    """파일 이름에 줄바꿈·'::' 가 있어도 Actions 명령으로 읽히지 않게 한 줄로 만듭니다."""
    return re.sub(r"[\r\n\u2028\u2029\x00-\x1f]+", " ", str(m)).replace("::", ": :")
def safe_out(text):
    return "\n".join((" " + ln if ln.lstrip().startswith("::") else ln) for ln in str(text).splitlines())
def check(cid, ok, msg=""): res.append((cid, bool(ok), safe(msg)))
def mk(cid, name, body=None, card=True):
    data = body.encode() if isinstance(body, str) else body if body is not None else f"내용-{cid}-{name}".encode()
    (D / name).write_bytes(data)
    if card: expect_card[name] = (cid, data)
    else: expect_none.append((cid, name))
def md(name, text, enc="utf-8"): (D / name).write_bytes(text.encode(enc))

# ---- A. 파일 이름 종류 ----
mk("A1", "中文文件名测试.docx"); mk("A2", "繁體中文檔案.pdf"); mk("A3", "日本語のファイル.txt")
mk("A4", "Привет мир.docx"); mk("A5", "ملف عربي.pdf"); mk("A6", "Ελληνικά.txt"); mk("A7", "ไฟล์ภาษาไทย.docx")
mk("A8", nfd("café résumé.pdf")); mk("A9", nfd("한글 분해형 파일.docx")); mk("A10", "😀 파일 📄.docx")
mk("A11", "长" * 70 + ".docx"); mk("A12", "report #1 (final).pdf"); mk("A13", "q?a&b=c%20d+e.txt")
mk("A14", "it's \"quoted\".txt"); mk("A15", "<b>bold<i>.txt"); mk("A16a", "UPPER.DOCX"); mk("A16b", "Mixed.PdF")
mk("A17a", "-dash.pdf"); mk("A17b", ".hidden.txt"); mk("A17c", "_underscore.pdf")
for e in ("csv", "hwp", "hwpx", "xlsx", "pptx"): mk("A18-" + e, f"형식시험.{e}")
mk("C2a", "보고서.pdf"); mk("C2b", "보고서.docx")
mk("C1a", nfd("충돌.txt"), "분해형 내용"); mk("C1b", nfc("충돌.txt"), "완성형 내용")
# E9 첫 글자 시험용 이름
GLYPH = {"🇰🇷 국기.pdf": "🇰🇷", "👨‍👩‍👧 가족.pdf": "👨‍👩‍👧", "​숨김.pdf": "숨", " 공백시작.pdf": "공", "́악센트.pdf": "악"}
for n in GLYPH: mk("E9", n)
for n in ("압축.zip", "프로그램.exe", "확장자없음", "옛문서.doc", "영상.mp4"): mk("C3", n, card=False)
for n in ("evil.html", "evil.js", "evil.svg"): mk("C4", n, "<script>alert(1)</script>", card=False)

# ---- B. 글과 그림 ----
md("중文文章.md", "---\ntitle: 中文标题 테스트\nsummary: 摘要内容\ncover: 封面.png\n---\n# 你好\n본문"); (D / "封面.png").write_bytes(b"\x89PNG-fake")
md("english post.md", "Hello **world**")
md("@@@.md", "기호만 있는 이름 AAA"); md("###.md", "기호만 있는 이름 BBB")
md("가 나.md", "내용-가나-공백"); md("가-나.md", "내용-가나-하이픈")
(T / "x.png").write_bytes(b"\x89PNG-outside")                       # 사이트 밖(docs 바깥)의 실제 그림
md("표지글.md", "---\ntitle: 나쁜 표지\ncover: https://evil.example/x.png\n---\nx")
md("표지글2.md", "---\ntitle: 경로 표지\ncover: ../x.png\n---\nx")
md("표지글3.md", f"---\ntitle: 절대 표지\ncover: {T}/x.png\n---\nx")
XSS = ('<script>alert(1)</script>\n<img src=x onerror=alert(1)>\n[x](javascript:alert(1))\n[y](JaVaScRiPt:alert(2))\n'
       '[z](&#106;avascript:alert(3))\n[d](data:text/html;base64,PHNjcmlwdD4=)\n<iframe src="//evil"></iframe>\n'
       '<svg onload=alert(4)></svg>\n<style>body{display:none}</style>\n<meta http-equiv=refresh content="0;url=//evil">')
md("스크립트글.md", XSS)
(D / "짝없는그림.jpg").write_bytes(b"\xff\xd8fake")
mk("pair", "쌍.pdf"); (D / "쌍.jpg").write_bytes(b"\xff\xd8pairfake")
(D / "두장.jpg").write_bytes(b"\xff\xd8two-jpg"); (D / "두장.png").write_bytes(b"\x89PNG-two-png")   # 같은 이름·다른 그림 확장자

# ---- E. 글 인코딩·구조 ----
md("gbk글.md", "---\ntitle: GBK标题\n---\n你好世界", enc="gb18030")
md("bom글.md", "﻿---\ntitle: BOM제목\n---\n본문", enc="utf-8")
md("utf16글.md", "---\ntitle: 유니코드16\n---\n본문", enc="utf-16")
md("날짜글.md", "---\ntitle: 이상한 날짜\ndate: 어제\n---\nx")
md("따옴표표지.md", "---\ntitle: 따옴표 표지\ncover: \"표지그림.png\"\n---\nx"); (D / "표지그림.png").write_bytes(b"\x89PNG-q")
(D / "글속링크.md").write_bytes("---\ntitle: 글속링크\n---\n![사진](사진.png)\n\n[문서](보고서.pdf)\n\n[한글](한글%20분해형%20파일.docx)".encode())
(D / "사진.png").write_bytes(b"\x89PNG-photo")
(D / "폴더.pdf").mkdir(); (D / "폴더.pdf" / "안.txt").write_text("x")           # 확장자가 붙은 폴더
os.symlink(T / "없는곳", D / "깨진.pdf")                                         # 깨진 바로가기
(T / "outside.txt").write_text("사이트 밖 비밀"); os.symlink(T / "outside.txt", D / "바로가기.txt")   # 밖을 가리키는 바로가기

# ---- F. 2차 독립 시험에서 찾은 문제 ----
md("cp949글.md", "---\ntitle: 한국어 제목 보고서\n---\n오늘의 말씀 본문입니다", enc="cp949")
md("cp949짧은글.md", "삼성전자 결과 보고\n짧은 한국어 문서", enc="cp949")
md("big5글.md", "---\ntitle: 繁體中文標題內容\n---\n今天的內容是這樣的", enc="big5")
md("sjis글.md", "---\ntitle: 日本語のタイトルです\n---\n今日の内容はこれです", enc="shift_jis")
(D / "알수없음.md").write_bytes(b"\x81\x82\x83\x84\xfd\xfe\xff\x80")            # 판별 불가 → 깨진 글 공개 금지(건너뜀)
(D / "코드글.md").write_text("---\ntitle: 코드글\n---\n```\n![](사진.png)\n[문서](보고서.pdf)\n<img src=\"사진.png\">\n```\n\n`[인라인](사진.png)` 그리고 `<a href=\"보고서.pdf\">`\n", encoding="utf-8")
(D / "링크모양.md").write_text("---\ntitle: 링크모양\n---\n![제목](사진.png \"그림 제목\")\n\n![점](./사진.png)\n\n[쪽](보고서.pdf#page=2)\n\n![대문자](사진.PNG)\n\n[참조][r]\n\n[r]: 보고서.pdf\n\n<img src=\"사진.png\">\n", encoding="utf-8")
mk("F-junk", "~$워드잠금.docx", card=False); mk("F-junk", ".DS_Store", card=False); mk("F-junk", "Thumbs.db", card=False)
md("가" * 84 + ".md", "---\ntitle: 아주 긴 이름의 글\n---\n본문")
(D / "앞빈줄.md").write_text("\n\n---\ntitle: 앞빈줄 제목\n---\n본문", encoding="utf-8")
(D / "끝줄바꿈없음.md").write_text("---\ntitle: 끝줄바꿈없음 제목\n---", encoding="utf-8")
md("날짜숫자.md", "---\ntitle: 숫자날짜\ndate: 20260101\n---\nx")
mk("F-flag", "🏴󠁧󠁢󠁥󠁮󠁧󠁿 영국.pdf"); GLYPH["🏴󠁧󠁢󠁥󠁮󠁧󠁿 영국.pdf"] = "🏴󠁧󠁢󠁥󠁮󠁧󠁿"
mk("F-punct", "(주)회사.pdf"); mk("F-punct", "“인용”.pdf"); GLYPH["(주)회사.pdf"] = "주"; GLYPH["“인용”.pdf"] = "인"
(D / "고아.md").write_bytes(b"\xff\xfe\x00"); (D / "고아.jpg").write_bytes(b"\xff\xd8orphan")   # 망가진 글 + 같은 이름 그림
md("A.md", "대문자 확장자 글 소문자"); (D / "a.MD").write_text("대문자 확장자 글 대문자", encoding="utf-8")

# ---- G. 3차 독립 시험에서 찾은 문제 ----
md("짧은gbk.md", "购物清单\n", enc="gb18030")
md("짧은big5.md", "學習筆記\n", enc="big5")
md("짧은gbk2.md", "学习\n", enc="gb18030")                         # 우연히 올바른 UTF-8 이 되는 짧은 GBK
mk("G-inj", "x\n::error title=가짜::INJECTED\n::add-mask::secret.zip", card=False)   # 파일 이름으로 Actions 명령 주입 시도
mk("G-appledouble", "._real.pdf", card=False)
md("글A.md", "---\ntitle: 글A\n---\n[다른글](글B.md)\n\n## 소개\n\n[목차](#소개)")
md("글B.md", "---\ntitle: 글B\n---\n본문 B")
md("표지바꿈.md", "---\ntitle: 표지바꿈\ncover: 다른그림.png\n---\nx")
(D / "표지바꿈.png").write_bytes(b"\x89PNG-orig"); (D / "다른그림.png").write_bytes(b"\x89PNG-other")

# git 저장소로 만들어 '올린 날짜' 경로까지 시험
env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t",
           GIT_AUTHOR_DATE="2020-01-02T03:04:05", GIT_COMMITTER_DATE="2020-01-02T03:04:05")
subprocess.run(["git", "init", "-q"], cwd=T, env=env); subprocess.run(["git", "add", "-A"], cwd=T, env=env, capture_output=True)
subprocess.run(["git", "commit", "-q", "-m", "t"], cwd=T, env=env, capture_output=True)

def build():
    t0 = time.time()
    r = subprocess.run([sys.executable, "build.py"], cwd=T, capture_output=True, text=True, timeout=300)
    return r, time.time() - t0
r, sec = build()
check("D4", r.returncode == 0, f"{sec:.1f}초 / {(r.stdout.strip().splitlines() or [r.stderr[-200:]])[-1]}")
if r.returncode != 0:
    print(safe_out(r.stdout), safe_out(r.stderr))
else:
    dist = T / "dist"; idx = (dist / "index.html").read_text(encoding="utf-8")
    cards = re.findall(r'<a class="card" href="([^"]*)" data-s="([^"]*)"><div class="thumb">(.*?)</div><div class="body"><h3>(.*?)</h3><div class="meta"><span class="tag">(.*?)</span>([^<]*)</div></div></a>', idx, re.S)
    class Q(http.server.SimpleHTTPRequestHandler):
        def __init__(s, *a, **k): super().__init__(*a, directory=str(dist), **k)
        def log_message(s, *a): pass
    srv = socketserver.TCPServer(("127.0.0.1", 0), Q); base = f"http://127.0.0.1:{srv.server_address[1]}/index.html"
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    def fetch(href, b=base):
        try:
            with urlopen(urljoin(b, html.unescape(href)), timeout=10) as x: return x.status, x.read()
        except Exception as e: return 0, repr(e).encode()
    U = lambda s: html.unescape(s)
    # A: 카드 → 링크 열림 + 내용 일치
    bodies = {}
    for href, ds, th, title, tag, date in cards: bodies.setdefault(fetch(href)[1], []).append(fetch(href)[0])
    for name, (cid, data) in expect_card.items():
        hit = bodies.get(data, [])
        check(cid, bool(hit) and all(s == 200 for s in hit), f"{name[:18]}… 링크 {len(hit)}개 열림")
    # 카드 수(정확히)
    EXPECT_POSTS = 34   # 시험 입력의 글(.md) 중 올라가야 하는 개수(알수없음.md·고아.md 는 건너뜀)
    EXPECT_IMG = 6      # 그림 카드: 짝없는그림, 두장.jpg, 두장.png, 사진.png, 고아.jpg (짝이 있는 封面·쌍·표지그림 제외)
    n_img_cards = sum(1 for c in cards if c[4] == "그림"); n_post = sum(1 for c in cards if c[4] == "글")
    check("D5a", n_post == EXPECT_POSTS, f"글 카드 {n_post}개(기대 {EXPECT_POSTS})")
    check("D5b", n_img_cards == EXPECT_IMG, f"그림 카드 {n_img_cards}개(기대 {EXPECT_IMG}): " + ", ".join(sorted(U(c[3]) for c in cards if c[4] == "그림")))
    check("D5", len(cards) == len(expect_card) + EXPECT_POSTS + EXPECT_IMG, f"카드 {len(cards)} = 파일 {len(expect_card)} + 글 {EXPECT_POSTS} + 그림 {EXPECT_IMG}")
    # D1/D2: 제목·첫 글자
    bad = [U(t) for _, _, th, t, _, _ in cards if not unicodedata.is_normalized("NFC", U(t + th))]
    check("D1", not bad, f"비정규 {len(bad)}개")
    def glyph(th): return U(th) if "<img" not in th else None
    lone = [glyph(th) for _, _, th, *_ in cards if glyph(th) and len(glyph(th)) == 1 and (0x1100 <= ord(glyph(th)) <= 0x11FF or 0x3130 <= ord(glyph(th)) <= 0x318F)]
    check("D1b", not lone, f"낱자 썸네일 {lone}")
    invis = [repr(glyph(th)) for _, _, th, *_ in cards if glyph(th) is not None and not any(unicodedata.category(ch)[0] in "LNPS" for ch in glyph(th))]
    check("D2", not invis, f"안 보이는 첫 글자 {invis}")
    for n, g in GLYPH.items():
        got = [glyph(th) for _, _, th, t, *_ in cards if nfc(U(t)) == nfc(Path(n).stem) or nfc(U(t)) == nfc(Path(n).stem).strip()]
        check("E9", got and g in got, f"{n!r} 첫 글자 기대 {g!r} 실제 {got}")
    check("A15", "<b>bold<i>" not in idx and "&lt;b&gt;bold&lt;i&gt;" in idx, "HTML 문자 이스케이프")
    # C1/C3/C4
    c1 = [fetch(c[0]) for c in cards if nfc(U(c[3])).startswith("충돌")]
    check("C1", len(c1) == 2 and len({d for _, d in c1}) == 2, f"충돌 카드 {len(c1)}개, 내용 {len({d for _, d in c1})}종")
    files_out = [p.name for p in (dist / "files").iterdir()]
    for cid, n in expect_none:
        check(cid, nfc(n) not in [nfc(x) for x in files_out] and not any(nfc(n) == nfc(U(c[3])) + Path(n).suffix for c in cards), f"{n} 미복사·카드없음")
    check("C4all", not [x for x in files_out if Path(x).suffix.lower() in (".html", ".js", ".svg")], "dist/files 에 실행 가능 형식 없음")
    check("E6", "바로가기.txt" not in files_out and not any("사이트 밖 비밀".encode() in (dist / "files" / x).read_bytes() for x in files_out), "밖을 가리키는 바로가기 미복사")
    check("E4", not any("폴더" == nfc(U(c[3])) for c in cards) and "안.txt" not in files_out, "폴더·깨진 바로가기 건너뜀(빌드는 계속)")
    # B 글
    post_links = [c[0] for c in cards if c[4] == "글"]
    pages = {h: fetch(h) for h in post_links}
    arts = {h: (re.search(r"<article>(.*?)</article>", d.decode("utf-8", "ignore"), re.S) or [None, ""])[1] for h, (s, d) in pages.items()}
    allart = "\n".join(arts.values())
    check("B1", "中文标题" in allart, "중국어 제목 글")
    check("B2", "Hello" in allart, "영어 글")
    check("B3", len(set(post_links)) == len(post_links) and "AAA" in allart and "BBB" in allart and "내용-가나-공백" in allart and "내용-가나-하이픈" in allart,
          f"글 카드 {len(post_links)}개, 링크 고유 {len(set(post_links))}, 기호·공백 이름 글 내용 모두 보존")
    cn = [c for c in cards if "中文标题" in U(c[3])]
    check("B4", bool(cn) and "<img" in cn[0][2] and fetch(re.search(r'src="([^"]*)"', cn[0][2]).group(1))[0] == 200, "cover: 封面.png 사용")
    ev = [c for c in cards if U(c[3]) in ("나쁜 표지", "경로 표지", "절대 표지")]
    check("B5", len(ev) == 3 and all("<img" not in c[2] for c in ev) and "x.png" not in files_out, "바깥 주소·../·절대경로 cover 거절(밖의 실제 그림도 복사 안 됨)")
    bad_pat = re.compile(r"<script|<iframe|<style|<meta|<svg|\sonerror|\sonload|javascript:|data:text", re.I)
    xs = arts[[h for h in post_links if "스크립트" in (U(next(c[3] for c in cards if c[0] == h)))][0]]
    check("B6", not bad_pat.search(html.unescape(xs)) and not bad_pat.search(xs), "글 본문에 위험 코드·변형 없음")
    check("B7", any(U(c[3]) == "짝없는그림" and c[4] == "그림" for c in cards), "그림 카드")
    check("B7b", sum(1 for c in cards if nfc(U(c[3])) == "두장") == 2, "같은 이름·다른 확장자 그림 두 장 모두 카드")
    check("pair", any(U(c[3]) == "쌍" and "<img" in c[2] for c in cards), "같은 이름 그림이 카드 그림")
    # E 인코딩·구조
    titles = [U(c[3]) for c in cards]
    check("E1", "GBK标题" in titles and any("你好世界" in a for a in arts.values()), "GBK(중국어 메모장) 글을 읽음")
    check("E2", "BOM제목" in titles, "BOM 붙은 글의 제목")
    check("E3", "유니코드16" in titles, "UTF-16 글")
    d10 = [c for c in cards if U(c[3]) == "이상한 날짜"]
    check("E10", bool(d10) and d10[0][5] == "2020-01-02" and cards[0][5] != "어제", f"잘못된 날짜 → 올린 날짜 사용({d10[0][5] if d10 else '-'}), 맨 위로 안 올라감")
    q = [c for c in cards if U(c[3]) == "따옴표 표지"]
    check("E11", bool(q) and "<img" in q[0][2], "cover 값에 따옴표가 있어도 사용")
    gl = [h for h in post_links if U(next(c[3] for c in cards if c[0] == h)) == "글속링크"]
    ok8 = bool(gl)
    if gl:
        pg = pages[gl[0]][1].decode("utf-8", "ignore"); links = re.findall(r'(?:src|href)="(\.\./files/[^"]*)"', pg)
        ok8 = len(links) == 3 and all(fetch(l, urljoin(base, gl[0]))[0] == 200 for l in links)
    check("E8", ok8, "글 속 그림·문서·한글 이름 링크가 열림")
    check("E12", any(c[5] == "2020-01-02" for c in cards), "올린 날짜(git)를 읽음")
    # E13 건너뜀 안내
    out = r.stdout
    check("E13", all(k in out for k in ("옛문서.doc", "압축.zip", "폴더.pdf", "깨진.pdf", "바로가기.txt")), "건너뛴 파일을 빌드 로그로 알림")
    # E14 글 주소 안정성: 충돌하는 새 글을 추가해도 기존 글 주소가 안 바뀜
    before = {U(c[3]): c[0] for c in cards if c[4] == "글"}
    md("가 나 다.md", "새 글"); md("가나.md", "새 글2"); md("a-2.md", "새 글3"); md("a b.md", "새 글4")
    r2, _ = build(); idx2 = (dist / "index.html").read_text(encoding="utf-8")
    after = {U(m[3]): m[0] for m in re.findall(r'<a class="card" href="([^"]*)" data-s="([^"]*)"><div class="thumb">(.*?)</div><div class="body"><h3>(.*?)</h3><div class="meta"><span class="tag">(.*?)</span>', idx2, re.S) if m[4] == "글"}
    check("E14", r2.returncode == 0 and all(after.get(k) == v for k, v in before.items()), "새 글을 올려도 기존 글 주소가 그대로")
    # F 새 항목
    F = lambda t: next((c for c in cards if U(c[3]) == t), None)
    check("F1", F("한국어 제목 보고서") is not None, "CP949 한국어 글이 깨지지 않음")
    check("F1b", any("삼성전자" in a for a in arts.values()) or any(U(c[3]) == "cp949짧은글" for c in cards), "짧은 CP949 글")
    check("F2", F("繁體中文標題內容") is not None, "Big5 번체 글")
    check("F3", F("日本語のタイトルです") is not None, "Shift-JIS 일본어 글")
    check("F4", F("알수없음") is None and not any(c[4] == "글" and U(c[3]) == "고아" for c in cards) and not any("�" in U(c[3]) for c in cards), "판별 불가·망가진 글은 건너뜀(깨진 제목 없음)")
    check("F4b", any(U(c[3]) == "고아" and c[4] == "그림" for c in cards), "망가진 글의 표지 그림은 그림 카드로 살아남음")
    st = (dist / "status.html").read_text(encoding="utf-8") if (dist / "status.html").exists() else ""
    check("F5", "알수없음.md" in st and "고아.md" in st, "status.html 에 건너뛴 글 기록")
    code = [h for h in post_links if U(next(c[3] for c in cards if c[0] == h)) == "코드글"]
    cg = arts[code[0]] if code else ""
    check("F6", bool(code) and "../files/" not in cg and "사진.png" in cg, "코드 블록 속 예시는 링크로 바꾸지 않음")
    lm = [h for h in post_links if U(next(c[3] for c in cards if c[0] == h)) == "링크모양"]
    lp = arts[lm[0]] if lm else ""
    ls = re.findall(r'(?:src|href)="(\.\./files/[^"]*)"', lp)
    check("F7", bool(lm) and len(ls) == 6 and all(fetch(l, urljoin(base, lm[0]))[0] == 200 for l in ls), f"제목·./·#쪽·대문자·참조형·raw img 링크 {len(ls)}/6 열림")
    junk = [x for x in files_out if x in ("~$워드잠금.docx", ".DS_Store", "Thumbs.db")]
    check("F8", not junk and not any("~$" in U(c[3]) for c in cards), "워드 잠금·운영체제 임시 파일 제외")
    check("F9", any(U(c[3]) == "아주 긴 이름의 글" for c in cards), "아주 긴 이름(84자)의 글")
    check("F10", F("앞빈줄 제목") is not None and F("끝줄바꿈없음 제목") is not None, "앞 빈 줄·끝 줄바꿈 없는 front-matter")
    check("F11", (F("숫자날짜") or [0]*6)[5] == "2020-01-02", "date: 20260101 은 날짜로 안 받고 올린 날짜 사용")
    # F13 빈 사이트 방지: 올릴 문서가 있는데 카드가 0개면 빌드 실패(종료코드 1), 일부만 실패하면 계속(0)
    for name, files, want in (("bad_only", {"x.md": b"\x81\x82\x83\x84\xfd\xfe\xff\x80"}, 1), ("mixed", {"x.md": b"\x81\x82\x83\x84\xfd\xfe\xff\x80", "ok.txt": b"ok"}, 0), ("junk_only", {"~$a.docx": b"x", "._b.pdf": b"y"}, 0)):
        t2 = Path(tempfile.mkdtemp(prefix="blogtest2_")); (t2 / "docs").mkdir()
        for f in ("build.py", "site.json", "requirements.txt"): shutil.copy(SRC / f, t2 / f)
        for fn, data in files.items(): (t2 / "docs" / fn).write_bytes(data)
        rc = subprocess.run([sys.executable, "build.py"], cwd=t2, capture_output=True, text=True).returncode
        check("F13-" + name, rc == want, f"종료코드 {rc}(기대 {want})")
    # G 새 항목
    def art_of(title):
        """제목(파일 이름) 부분을 뺀 본문만 돌려줍니다."""
        h = next((c[0] for c in cards if U(c[3]) == title and c[4] == "글"), None)
        return re.sub(r'<h1>.*?</h1>|<p class="meta">.*?</p>', "", arts.get(h, ""), flags=re.S) if h else ""
    check("G1", "购物清单" in art_of("짧은gbk") and not re.search(r"[가-힣]", art_of("짧은gbk")), "짧은 GBK(购物清单)가 한글로 깨지지 않음")
    check("G2", "學習筆記" in art_of("짧은big5") and not re.search(r"[가-힣]", art_of("짧은big5")), "짧은 Big5(學習筆記)가 한글로 깨지지 않음")
    g3 = art_of("짧은gbk2")
    check("G3", "学习" in g3 and not re.search(r"[\u0370-\u04FF]", g3), "짧은 GBK(学习)가 키릴·그리스 글자로 깨지지 않음")
    env = dict(os.environ, GITHUB_ACTIONS="true")
    r3 = subprocess.run([sys.executable, "build.py"], cwd=T, capture_output=True, text=True, env=env)
    cmds = [ln for ln in r3.stdout.splitlines() if ln.startswith("::")]
    check("G4", bool(cmds) and all(ln.startswith("::warning ") for ln in cmds) and not any(("::error" in ln or "::add-mask" in ln) for ln in r3.stdout.splitlines()), f"Actions 명령 {len(cmds)}줄 모두 warning, 주입 없음")
    check("G5", "._real.pdf" not in files_out and not any(U(c[3]).startswith("._") for c in cards), "맥 보조 파일(._) 제외")
    ga = next((c[0] for c in cards if U(c[3]) == "글A" and c[4] == "글"), None)
    la = arts.get(ga, "")
    m = re.search(r'href="([^"#]*)"[^>]*>다른글', la)
    check("G6", bool(m and ga) and fetch(m.group(1), urljoin(base, ga))[0] == 200, "글끼리 링크가 열림")
    check("G7", 'id="소개"' in la and 'href="#소개"' in la, "한글 제목 목차 링크(#소개)")
    from urllib.parse import unquote as _uq
    cv = next((c for c in cards if U(c[3]) == "표지바꿈" and c[4] == "글"), None)
    check("G8", bool(cv) and "다른그림" in nfc(_uq(re.search(r'src="([^"]*)"', cv[2]).group(1))) and any(U(c[3]) == "표지바꿈" and c[4] == "그림" for c in cards), "cover: 로 다른 그림을 고르면 원래 그림은 그림 카드로 남음")
    srv.shutdown()
    json.dump({"dist": str(dist)}, open(T / "t.json", "w"))

ok = sum(1 for _, o, _ in res if o)
print(f"\n=== 업로드 시험 결과: {ok}/{len(res)} 통과 (임시 폴더 {T}) ===")
for cid, o, m in res: print(("PASS " if o else "FAIL ") + cid.ljust(7) + m)
print("DIST=" + str(T / "dist"))
sys.exit(0 if ok == len(res) else 1)
