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

def check(cid, ok, msg=""): res.append((cid, bool(ok), msg))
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
    print(r.stdout, r.stderr)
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
    n_img_cards = sum(1 for c in cards if c[4] == "그림"); n_post = sum(1 for c in cards if c[4] == "글")
    check("D5", len(cards) == len(expect_card) + n_post + n_img_cards, f"카드 {len(cards)} = 파일 {len(expect_card)} + 글 {n_post} + 그림 {n_img_cards}")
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
    md("가 나 다.md", "새 글"); md("가나.md", "새 글2")
    r2, _ = build(); idx2 = (dist / "index.html").read_text(encoding="utf-8")
    after = {U(m[3]): m[0] for m in re.findall(r'<a class="card" href="([^"]*)" data-s="([^"]*)"><div class="thumb">(.*?)</div><div class="body"><h3>(.*?)</h3><div class="meta"><span class="tag">(.*?)</span>', idx2, re.S) if m[4] == "글"}
    check("E14", r2.returncode == 0 and all(after.get(k) == v for k, v in before.items()), "새 글을 올려도 기존 글 주소가 그대로")
    srv.shutdown()
    json.dump({"dist": str(dist)}, open(T / "t.json", "w"))

ok = sum(1 for _, o, _ in res if o)
print(f"\n=== 업로드 시험 결과: {ok}/{len(res)} 통과 (임시 폴더 {T}) ===")
for cid, o, m in res: print(("PASS " if o else "FAIL ") + cid.ljust(7) + m)
print("DIST=" + str(T / "dist"))
sys.exit(0 if ok == len(res) else 1)
