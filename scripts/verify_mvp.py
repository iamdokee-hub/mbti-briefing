#!/usr/bin/env python3
"""MBTI 이슈 브리핑 웹 MVP — 헤드리스 Chrome 검증 (안 A 반영분: 2026-12-26)

확인하는 것
  · 데스크톱(1280×800) · 모바일(390×844) 밝은/어두운 모드, 가로 넘침 없음, 콘솔 오류 0
  · 첫 화면 카드 3장(가벼운 2 + 핵심 시사 1) → '더 보기' 후 6장(가벼운 2 → 핵심 2 → 유연 2)
  · 카드마다 출처 2곳 이상 + '출처' 라벨, 'AI가 요약한 내용입니다' 표시
  · 오늘의 2택 투표: 선택 → 양쪽 해설 → localStorage 저장 → 새로고침 유지 → 복사 → 선택 바꾸기
    가짜 집계(퍼센트 숫자) 없음
  · MBTI 유형 선택 시 6장 모두 유형 한 줄(lens) 표시 (정치 중립 카드는 lens 요소 자체가 없음)
  · 읽어 주기: 실제 MP3 재생(인트로 → 첫 카드로 순서 진행) · 날짜 페이지의 ../ 오디오 경로
  · 고정 주소 audio/today.mp3 재생 가능 · 모든 오디오 HTTP 200
  · 스크린샷: previews/mobile-main-v2.png, mobile-expanded-v2.png, mobile-poll-v2.png,
              mobile-dark-v2.png, desktop-main-v2.png

사용법: python3 scripts/verify_mvp.py
"""
from __future__ import annotations

import functools
import http.server
import json
import re
import socketserver
import sys
import threading
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
PREV = ROOT / "previews"
EXPECTED_ORDER = ["light1", "culture1", "eco1", "soc1", "flex1", "life1"]
EXPECTED_TAGS = ["가벼운 소셜 · 생활", "가벼운 문화 · 콘텐츠", "핵심 · 생활경제", "핵심 · 사회", "유연 · 연말 공감", "유연 · 생활 트렌드"]
POLL_KEY = "mbti_mvp_vote_2026-12-26"
CHROME_CANDIDATES = [
    "/workspace/.cache/cft/chrome-linux64/chrome",
    str(Path.home() / ".cache/ms-playwright/chromium"),
]

checks: list[dict] = []


def check(name: str, cond: bool, detail: str = "") -> bool:
    ok = bool(cond)
    checks.append({"name": name, "ok": ok, "detail": detail if not ok else ""})
    print(("PASS  " if ok else "FAIL  ") + name + (f"  — {detail}" if detail and not ok else ""))
    return ok


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):  # 콘솔 소음 제거
        pass


def start_server() -> tuple[socketserver.TCPServer, str]:
    handler = functools.partial(QuietHandler, directory=str(ROOT))
    socketserver.TCPServer.allow_reuse_address = True
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{port}"


def find_chrome() -> str | None:
    for c in CHROME_CANDIDATES:
        p = Path(c)
        if p.is_file():
            return str(p)
        if p.is_dir():
            hits = sorted(p.glob("chrome-linux*/chrome")) or sorted(p.glob("chrome-linux*/headless_shell"))
            if hits:
                return str(hits[0])
    return None


def attach_error_loggers(page, bucket: dict):
    page.on("console", lambda m: bucket["console"].append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: bucket["pageerror"].append(str(e)))
    page.on("response", lambda r: bucket["bad"].append(f"{r.status} {r.url}") if r.status >= 400 else None)


def overflow_ok(page) -> bool:
    return page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")


def main() -> int:
    PREV.mkdir(exist_ok=True)
    srv, base = start_server()
    chrome = find_chrome()
    print("chrome:", chrome or "(playwright 기본 chromium)")
    if not chrome:
        print("Chrome 실행 파일을 찾지 못했습니다.", file=sys.stderr)
        return 1

    all_errors: dict[str, dict] = {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=chrome, headless=True,
            args=["--autoplay-policy=no-user-gesture-required", "--no-sandbox", "--disable-dev-shm-usage"],
        )

        # ══════════════════════════ 1) 모바일 · 밝은 모드 ══════════════════════════
        ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                  is_mobile=True, has_touch=True, locale="ko-KR", color_scheme="light")
        ctx.grant_permissions(["clipboard-read", "clipboard-write"])
        page = ctx.new_page()
        errs = {"console": [], "pageerror": [], "bad": []}
        all_errors["mobile-light"] = errs
        attach_error_loggers(page, errs)

        page.goto(base + "/index.html", wait_until="load")
        check("모바일 밝은: 타이틀", "MBTI 이슈 브리핑" in page.title(), page.title())
        check("모바일 밝은: 헤더 문구 'AI가 요약한 내용입니다'", "AI가 요약한 내용입니다" in page.inner_text("header"))
        check("모바일 밝은: 푸터 'AI가 요약한 내용입니다.'", "AI가 요약한 내용입니다." in page.inner_text("footer"))

        cards0 = page.evaluate("""() => Array.from(document.querySelectorAll('.card')).map(c => ({
            id:c.dataset.id, cat:c.dataset.cat, hidden:c.hidden,
            tag:c.querySelector('.tag').textContent.trim(),
            links:c.querySelectorAll('.clinks a').length,
            srcLabel:!!c.querySelector('.clinks .clabel')}))""")
        check("카드 총 6장(데이터 순서)", [c["id"] for c in cards0] == EXPECTED_ORDER, str([c["id"] for c in cards0]))
        check("첫 화면 보이는 카드 3장", sum(1 for c in cards0 if not c["hidden"]) == 3,
              str([c["id"] for c in cards0 if not c["hidden"]]))
        check("첫 화면 카드 = 가벼운 2 + 핵심 시사 1", [c["id"] for c in cards0 if not c["hidden"]] == ["light1", "culture1", "eco1"],
              str([c["id"] for c in cards0 if not c["hidden"]]))
        check("카테고리 배지 순서", [c["tag"] for c in cards0] == EXPECTED_TAGS, str([c["tag"] for c in cards0]))
        check("카드마다 '출처' 라벨", all(c["srcLabel"] for c in cards0))
        check("카드마다 출처 링크 2곳 이상", all(c["links"] >= 2 for c in cards0), str([c["links"] for c in cards0]))
        check("모바일 밝은: 가로 넘침 없음", overflow_ok(page))
        page.screenshot(path=str(PREV / "mobile-main-v2.png"))
        check("스크린샷 mobile-main-v2.png 저장", (PREV / "mobile-main-v2.png").is_file())

        # 더 보기
        page.click("#moreBtn")
        page.wait_for_timeout(700)
        vis_ids = page.evaluate("() => Array.from(document.querySelectorAll('.card:not([hidden])')).map(c => c.dataset.id)")
        check("'더 보기' 후 6장 모두 보임(순서 유지)", vis_ids == EXPECTED_ORDER, str(vis_ids))
        check("'더 보기' 라벨 '접기'로 바뀜", page.inner_text("#moreLabel").strip() == "접기", page.inner_text("#moreLabel"))
        check("더 보기 후 가로 넘침 없음", overflow_ok(page))
        page.evaluate("window.scrollTo(0, 0)")
        page.wait_for_timeout(150)
        page.click("#moreBtn")  # 다시 접고 펼친 상태로 두기 위해 한 번 더
        page.click("#moreBtn")
        page.wait_for_timeout(700)
        page.screenshot(path=str(PREV / "mobile-expanded-v2.png"))
        page.evaluate("document.getElementById('moreBtn').scrollIntoView({block:'start'})")
        page.wait_for_timeout(200)

        # ══════════════════════════ 2) 오늘의 2택 투표 ══════════════════════════
        poll = page.evaluate("() => document.getElementById('poll').innerText")
        check("투표 문구에 퍼센트 숫자 없음(가짜 집계 금지)", not re.search(r"\d+\s*(%|％|퍼센트)", poll), poll[:200])
        check("투표에 '오늘의 T/F 2택' 라벨", "오늘의 T/F 2택" in poll)
        check("투표 선택 전 결과 영역 숨김", page.is_hidden("#pollResult"))
        check("localStorage 투표 키 초기 상태 없음", page.evaluate(f"localStorage.getItem('{POLL_KEY}')") is None)

        page.evaluate("document.getElementById('poll').scrollIntoView({block:'center'})")
        page.wait_for_timeout(200)
        page.click('#pollOpts .pollopt[data-choice="T"]')
        page.wait_for_timeout(250)
        check("T 선택 → 결과 영역 표시", page.is_visible("#pollResult"))
        res_txt = page.inner_text("#pollResult")
        check("T 선택 → '내 선택 · T' 표시", "내 선택 · T" in res_txt, res_txt[:120])
        check("T 선택 → 내 선택 해설 카드 1개 + 반대쪽 1개",
              page.locator("#pollComments .pcard").count() == 2 and page.locator('#pollComments .pcard[data-mine="true"]').count() == 1,
              f"{page.locator('#pollComments .pcard').count()} / {page.locator('#pollComments .pcard[data-mine=\"true\"]').count()}")
        check("T 선택 → '내 선택 · T 해설'과 '반대쪽 · F 해설' 둘 다 보임",
              "내 선택 · T 해설" in res_txt and "반대쪽 · F 해설" in res_txt, res_txt[:200])
        check("T 선택 → 양쪽 해설 문구 포함", "가격과 대기 시간부터 계산" in res_txt and "줄 선 친구 마음" in res_txt)
        check("T 선택 → 결과에도 퍼센트 숫자 없음", not re.search(r"\d+\s*(%|％|퍼센트)", res_txt))
        saved = page.evaluate(f"localStorage.getItem('{POLL_KEY}')")
        check("T 선택 → localStorage 키 저장", bool(saved) and json.loads(saved).get("choice") == "T", str(saved))
        check("T 버튼 aria-pressed=true", page.get_attribute('#pollOpts .pollopt[data-choice="T"]', "aria-pressed") == "true")
        try:  # 토스트가 사라진 뒤 깨끗한 화면으로 캡처
            page.wait_for_function("!document.getElementById('toast').classList.contains('show')", timeout=4500)
        except Exception:
            pass
        page.evaluate("document.getElementById('poll').scrollIntoView({block:'center'})")
        page.wait_for_timeout(200)
        page.screenshot(path=str(PREV / "mobile-poll-v2.png"))

        # 복사 버튼
        page.click("#pollCopy")
        page.wait_for_timeout(400)
        toast_txt = page.inner_text("#toast")
        check("'내 선택 복사하기' 토스트", "복사" in toast_txt, toast_txt)
        try:
            clip = page.evaluate("navigator.clipboard.readText()")
        except Exception as exc:  # 클립보드 읽기 권한이 막힌 환경
            clip = ""
            print("  (clipboard read 참고:", repr(exc)[:80], ")")
        check("복사된 문구에 내 선택 T 포함", ("나는 T!" in clip and "오늘의 T/F 2택" in clip), clip[:120])

        # 새로고침 유지
        page.reload(wait_until="load")
        check("새로고침 후 투표 유지(결과 표시)", page.is_visible("#pollResult"))
        check("새로고침 후 내 선택 T 유지", "내 선택 · T" in page.inner_text("#pollResult"))
        check("새로고침 후 T 버튼 aria-pressed=true",
              page.get_attribute('#pollOpts .pollopt[data-choice="T"]', "aria-pressed") == "true")

        # 선택 바꾸기
        page.evaluate("document.getElementById('poll').scrollIntoView({block:'center'})")
        page.click("#pollReset")
        page.wait_for_timeout(200)
        check("'선택 바꾸기' → 결과 숨김", page.is_hidden("#pollResult"))
        check("'선택 바꾸기' → localStorage 삭제", page.evaluate(f"localStorage.getItem('{POLL_KEY}')") is None)
        page.click('#pollOpts .pollopt[data-choice="F"]')
        page.wait_for_timeout(200)
        res_f = page.inner_text("#pollResult")
        check("F 선택 → '내 선택 · F' + 양쪽 해설", "내 선택 · F" in res_f and "반대쪽 · T 해설" in res_f and "내 선택 · F 해설" in res_f, res_f[:200])

        # ══════════════════════════ 3) MBTI 유형 한 줄 ══════════════════════════
        page.evaluate("window.scrollTo(0,0)")
        page.click("#mbtiChip")
        page.wait_for_timeout(200)
        check("유형 고르기 시트 열림", page.is_visible("#pickerView"))
        page.click('.tile[data-code="INTJ"]')
        page.wait_for_timeout(200)
        lens = page.evaluate("""() => Array.from(document.querySelectorAll('.card')).map(c => {
            const l = c.querySelector('.lens');
            return {id:c.dataset.id, hasLens:!!l, hidden:l?l.hidden:null, text:l?l.querySelector('.lens-text').textContent:'', group:l?l.dataset.group:null};
        })""")
        check("INTJ 선택 → 6장 모두 lens 표시", all(x["hasLens"] and x["hidden"] is False for x in lens), str(lens))
        check("INTJ 선택 → light1 lens 문구", lens[0]["text"].startswith("두쫀쿠→버터떡→머랭롤"), lens[0]["text"])
        check("INTJ 선택 → lens data-group=NT", all(x["group"] == "NT" for x in lens), str([x["group"] for x in lens]))
        check("유형 선택 후 안내바 숨김", page.is_hidden("#lensHint"))
        check("정치 카드(있다면)에는 lens 요소 없음",
              page.evaluate("document.querySelectorAll('.card[data-cat=\"pol\"] .lens').length === 0"))
        check("유형 선택 후 카드에 'INTJ' 칩 표시", "INTJ" in page.inner_text("#mbtiChip"))

        # ══════════════════════════ 4) 읽어 주기(실제 MP3 재생) ══════════════════════════
        page.evaluate("window.scrollTo(0,0)")
        page.click("#readBtn")
        page.wait_for_timeout(1800)
        st = page.evaluate("""() => { const p = document.getElementById('player');
            return {src:p.currentSrc, t:p.currentTime, paused:p.paused, dur:p.duration, status:document.getElementById('readStatus').textContent}; }""")
        check("읽어 주기 → 인트로 MP3 재생 중", st["src"].endswith("/audio/2026-12-26/intro.mp3") and st["t"] > 0.3 and not st["paused"], str(st))
        check("읽어 주기 상태 문구 '재생 중'", "재생 중" in st["status"], st["status"])
        # 인트로(약 15초)가 끝날 때까지 기다려 다음 트랙(light1)으로 넘어가는지 확인
        try:
            page.wait_for_function("() => document.getElementById('player').currentSrc.endsWith('/audio/2026-12-26/light1.mp3')", timeout=25000)
        except Exception:
            pass
        page.wait_for_timeout(800)
        st2 = page.evaluate("""() => { const p = document.getElementById('player'); return {src:p.currentSrc, t:p.currentTime, paused:p.paused}; }""")
        check("읽어 주기 → 다음 트랙 light1.mp3 로 이어 재생",
              st2["src"].endswith("/audio/2026-12-26/light1.mp3") and st2["t"] > 0.1 and not st2["paused"], str(st2))
        page.click("#readBtn")  # 멈추기
        page.wait_for_timeout(200)
        check("멈추기 → 버튼 라벨 '읽어 주기'로 복귀", page.inner_text("#readBtnLabel").strip() == "읽어 주기")

        # 오디오 파일 HTTP 200 + 합본 today.mp3 재생
        files = ["intro.mp3", "light1.mp3", "culture1.mp3", "eco1.mp3", "soc1.mp3", "flex1.mp3", "life1.mp3", "outro.mp3"]
        statuses = {}
        for f in files:
            r = page.request.get(base + "/audio/2026-12-26/" + f)
            statuses[f] = (r.status, len(r.body()))
        check("날짜 오디오 8개 HTTP 200 · 비어 있지 않음", all(s == 200 and n > 10000 for s, n in statuses.values()), str(statuses))
        rt = page.request.get(base + "/audio/today.mp3")
        check("audio/today.mp3 HTTP 200 · 크기 > 1MB", rt.status == 200 and len(rt.body()) > 1_000_000, f"{rt.status} {len(rt.body())}")
        check("audio/today.mp3 content-type audio/mpeg", "audio/mpeg" in (rt.headers.get("content-type") or ""), rt.headers.get("content-type", ""))

        today_play = page.evaluate("""() => new Promise(resolve => {
            const a = new Audio('/audio/today.mp3'); a.preload = 'auto';
            const out = {ok:false};
            a.addEventListener('loadedmetadata', () => { out.dur = a.duration; });
            a.play().then(() => { setTimeout(() => { out.t = a.currentTime; out.paused = a.paused;
                out.src = a.currentSrc; a.pause(); resolve(out); }, 1500); })
             .catch(e => { out.err = String(e); resolve(out); });
            setTimeout(() => resolve(out), 6000);
        })""")
        check("audio/today.mp3 헤드리스 Chrome 재생(1.5초 진행)",
              today_play.get("t", 0) > 0.5 and not today_play.get("paused", True) and 150 < today_play.get("dur", 0) < 240,
              str(today_play))

        # ══════════════════════════ 5) 날짜 페이지 /2026-12-26/ ══════════════════════════
        page.goto(base + "/2026-12-26/index.html", wait_until="load")
        check("날짜 페이지 타이틀", "2026.12.26" in page.title(), page.title())
        check("날짜 페이지: 어제 기준 배너 숨김", page.is_hidden("#staleBanner"))
        check("날짜 페이지: 가로 넘침 없음", overflow_ok(page))
        page.click("#readBtn")
        page.wait_for_timeout(1500)
        st3 = page.evaluate("() => document.getElementById('player').currentSrc")
        check("날짜 페이지: ../audio/2026-12-26/intro.mp3 재생", "/audio/2026-12-26/intro.mp3" in st3, st3)
        page.click("#readBtn")

        check("모바일 밝은: 콘솔 오류 0", len(errs["console"]) == 0, str(errs["console"][:3]))
        check("모바일 밝은: 페이지 예외 0", len(errs["pageerror"]) == 0, str(errs["pageerror"][:3]))
        check("모바일 밝은: 4xx/5xx 요청 0", len(errs["bad"]) == 0, str(errs["bad"][:3]))
        ctx.close()

        # ══════════════════════════ 6) 모바일 · 어두운 모드 ══════════════════════════
        ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                  is_mobile=True, has_touch=True, locale="ko-KR", color_scheme="dark")
        page = ctx.new_page()
        errs = {"console": [], "pageerror": [], "bad": []}
        all_errors["mobile-dark"] = errs
        attach_error_loggers(page, errs)
        page.goto(base + "/index.html", wait_until="load")
        bg = page.evaluate("getComputedStyle(document.body).backgroundColor")
        check("다크 모드 배경 적용", bg == "rgb(14, 21, 54)", bg)
        check("다크 모드: 가로 넘침 없음", overflow_ok(page))
        page.click('#pollOpts .pollopt[data-choice="T"]')
        page.wait_for_timeout(200)
        try:
            page.wait_for_function("!document.getElementById('toast').classList.contains('show')", timeout=4500)
        except Exception:
            pass
        page.evaluate("window.scrollTo(0, 0)")
        page.wait_for_timeout(250)
        page.screenshot(path=str(PREV / "mobile-dark-v2.png"))
        check("스크린샷 mobile-dark-v2.png 저장", (PREV / "mobile-dark-v2.png").is_file())
        check("다크 모드: 콘솔 오류 0", len(errs["console"]) == 0 and len(errs["pageerror"]) == 0 and len(errs["bad"]) == 0,
              str(errs["console"][:2] + errs["pageerror"][:2] + errs["bad"][:2]))
        ctx.close()

        # ══════════════════════════ 7) 데스크톱 1280×800 ══════════════════════════
        ctx = browser.new_context(viewport={"width": 1280, "height": 800}, locale="ko-KR", color_scheme="light")
        page = ctx.new_page()
        errs = {"console": [], "pageerror": [], "bad": []}
        all_errors["desktop"] = errs
        attach_error_loggers(page, errs)
        page.goto(base + "/index.html", wait_until="load")
        cols = page.evaluate("getComputedStyle(document.getElementById('cards')).gridTemplateColumns.split(' ').length")
        check("데스크톱: 카드 그리드 3열", cols == 3, str(cols))
        check("데스크톱: 가로 넘침 없음", overflow_ok(page))
        check("데스크톱: 첫 화면 3장 보이고 3장 숨김", page.locator(".card:visible").count() == 3 and page.locator(".card[hidden]").count() == 3)
        page.screenshot(path=str(PREV / "desktop-main-v2.png"))
        check("스크린샷 desktop-main-v2.png 저장", (PREV / "desktop-main-v2.png").is_file())
        page.click("#moreBtn")
        page.wait_for_timeout(500)
        check("데스크톱: 더 보기 후 6장 보임", page.locator(".card:visible").count() == 6)
        check("데스크톱: 더 보기 후 가로 넘침 없음", overflow_ok(page))
        check("데스크톱: 콘솔 오류 0", len(errs["console"]) == 0 and len(errs["pageerror"]) == 0 and len(errs["bad"]) == 0,
              str(errs["console"][:2] + errs["pageerror"][:2] + errs["bad"][:2]))
        ctx.close()
        browser.close()

    srv.shutdown()

    # ══════════════════════════ 요약 ══════════════════════════
    passed = sum(1 for c in checks if c["ok"])
    failed = [c for c in checks if not c["ok"]]
    print(f"\n검증 결과: {passed}/{len(checks)} 통과, 실패 {len(failed)}")
    for c in failed:
        print("  FAIL:", c["name"], c["detail"])
    report = {"passed": passed, "total": len(checks), "checks": checks, "errors": all_errors}
    (PREV / "verify-v2-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("리포트:", (PREV / "verify-v2-report.json").relative_to(ROOT))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
