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
import os
import re
import socketserver
import sys
import threading
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

LIB_PATH = "/workspace/.cache/sysroot/usr/lib/x86_64-linux-gnu:/workspace/.cache/sysroot/lib/x86_64-linux-gnu"
if Path(LIB_PATH.split(":")[0]).is_dir() and "LD_LIBRARY_PATH" not in os.environ:
    os.environ["LD_LIBRARY_PATH"] = LIB_PATH

ROOT = Path(__file__).resolve().parent.parent
PREV = ROOT / "previews"
EXPECTED_ORDER = ["light1", "culture1", "eco1", "soc1", "flex1", "life1"]
EXPECTED_TAGS = ["가벼운 소셜 · 생활", "가벼운 문화 · 콘텐츠", "핵심 · 생활경제", "핵심 · 사회", "유연 · 연말 공감", "유연 · 생활 트렌드"]
POLL_KEY = "mbti_mvp_vote_2026-12-26"
QUIZ_V2_KEY = "mbti_quiz_v2_result"
MORE_END_TEXT = "오늘 소식은 여기까지예요 · 내일 아침에 새 소식이 와요"
# 12문항 가볍게 보기 — 화면에 나오는 고정 순서(축이 연달아 겹치지 않게 섞음) + 문항별 보기 순서(flip)
EXPECTED_QUIZ = [
    {"axis": "EI", "flip": False, "q": "처음 보는 사람이 많은 자리에 가면?",
     "opts": [("E", "먼저 말 걸고 분위기를 트는 편"), ("I", "누가 말 걸어 줄 때까지 편하게 듣는 편")]},
    {"axis": "TF", "flip": True, "q": "친구가 고민을 털어놓을 때 먼저 나오는 말은?",
     "opts": [("T", "그래서 어떤 방법들이 있어? 같이 따져 보자"), ("F", "진짜 속상했겠다, 많이 힘들었지?")]},
    {"axis": "SN", "flip": False, "q": "새 소식을 볼 때 먼저 눈에 들어오는 건?",
     "opts": [("S", "무슨 일이 있었는지, 사실과 숫자"), ("N", "왜 생겼는지, 앞으로 어떤 흐름일지")]},
    {"axis": "JP", "flip": True, "q": "여행을 앞두고 나는 보통?",
     "opts": [("J", "동선과 예약 시간을 미리 정해 둔다"), ("P", "큰 틀만 잡고 현지에서 끌리는 대로")]},
    {"axis": "SN", "flip": False, "q": "새로운 앱·가전 사용법을 익힐 때?",
     "opts": [("S", "예시나 단계별 순서를 따라 해 본다"), ("N", "전체 구조와 원리부터 머릿속에 그린다")]},
    {"axis": "EI", "flip": True, "q": "주말 약속이 갑자기 취소됐을 때?",
     "opts": [("E", "아쉽다! 다른 사람한테 연락해 본다"), ("I", "오히려 좋아! 혼자 쉴 시간이 생겼다")]},
    {"axis": "JP", "flip": False, "q": "주말에 할 일이 여럿이면?",
     "opts": [("J", "순서를 정해 하나씩 끝낸다"), ("P", "기분 따라 손 가는 것부터 한다")]},
    {"axis": "TF", "flip": True, "q": "단톡방에서 의견이 갈릴 때 더 신경 쓰이는 건?",
     "opts": [("T", "누구 말이 맞는지, 근거와 논리"), ("F", "분위기가 상하지 않았는지, 사람들 마음")]},
    {"axis": "EI", "flip": False, "q": "회의가 끝난 뒤 나는?",
     "opts": [("E", "사람들 의견을 더 들어 보고 싶다"), ("I", "혼자 정리할 시간이 필요하다")]},
    {"axis": "JP", "flip": True, "q": "평일 저녁 약속을 잡는 스타일은?",
     "opts": [("J", "며칠 전엔 미리 시간·장소를 확정해야 편하다"), ("P", "그날 컨디션 보고 번개로 잡는 게 좋다")]},
    {"axis": "TF", "flip": False, "q": "동료가 실수했을 때 먼저 할 일은?",
     "opts": [("T", "원인과 재발 방지를 짚기"), ("F", "당황했을 마음을 먼저 챙기기")]},
    {"axis": "SN", "flip": True, "q": "물건을 살 때 먼저 보는 건?",
     "opts": [("S", "스펙과 후기의 숫자"), ("N", "쓰는 모습을 상상한 느낌")]},
]
# 최종 목표 유형 ESFJ: EI 2:1(비슷해요) · SN 3:0(확실) · TF 2:1(비슷해요) · JP 3:0(확실)
DESIRED_QUIZ_ANSWERS = ["E", "F", "S", "J", "S", "E", "J", "F", "I", "J", "T", "S"]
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

        # 소식 3개 더 보기 — 한 번 펼치면 비활성 끝 안내 (접기 없음)
        check("첫 화면 더 보기 버튼 라벨 '소식 3개 더 보기'", page.inner_text("#moreLabel").strip() == "소식 3개 더 보기", page.inner_text("#moreLabel"))
        check("첫 화면 더 보기 버튼 활성", not page.is_disabled("#moreBtn") and page.get_attribute("#moreBtn", "aria-expanded") == "false")
        page.click("#moreBtn")
        page.wait_for_timeout(700)
        vis_ids = page.evaluate("() => Array.from(document.querySelectorAll('.card:not([hidden])')).map(c => c.dataset.id)")
        check("'소식 3개 더 보기' 후 6장 모두 보임(순서 유지)", vis_ids == EXPECTED_ORDER, str(vis_ids))
        check("펼친 뒤 버튼 disabled + aria-expanded=true", page.is_disabled("#moreBtn") and page.get_attribute("#moreBtn", "aria-expanded") == "true")
        check("펼친 뒤 끝 안내 문구 표시", page.inner_text("#moreLabel").strip() == MORE_END_TEXT, page.inner_text("#moreLabel"))
        page.evaluate("document.getElementById('moreBtn').click()")  # 비활성 버튼은 눌러도 아무 일 없음
        page.wait_for_timeout(200)
        check("비활성 더 보기 버튼을 눌러도 6장·끝 안내 그대로",
              page.locator(".card:visible").count() == 6 and page.inner_text("#moreLabel").strip() == MORE_END_TEXT and page.is_disabled("#moreBtn"))
        check("더 보기 후 가로 넘침 없음", overflow_ok(page))
        page.screenshot(path=str(PREV / "mobile-expanded-v2.png"))
        check("스크린샷 mobile-expanded-v2.png 저장", (PREV / "mobile-expanded-v2.png").is_file())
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

        # ══════════════════════════ 5b) 12문항 가볍게 보기 + 레거시 4문항 localStorage 호환 ══════════════════════════
        data_json = json.loads((ROOT / "data" / "2026-12-26.json").read_text(encoding="utf-8"))
        lens_intj = data_json["items"][0]["lens"]["INTJ"]
        lens_esfj = data_json["items"][0]["lens"]["ESFJ"]
        ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                  is_mobile=True, has_touch=True, locale="ko-KR", color_scheme="light")
        page = ctx.new_page()
        errs_q = {"console": [], "pageerror": [], "bad": []}
        all_errors["quiz-legacy"] = errs_q
        attach_error_loggers(page, errs_q)
        page.goto(base + "/index.html", wait_until="load")
        page.evaluate("""() => {
            localStorage.setItem('mbti_type', 'INTJ');
            localStorage.setItem('mbti_source', 'quiz');
            localStorage.setItem('quiz_ei', 'E'); localStorage.setItem('quiz_sn', 'N');
            localStorage.setItem('quiz_tf', 'T'); localStorage.setItem('quiz_jp', 'J');
        }""")
        page.reload(wait_until="load")
        check("레거시 4문항 값(INTJ)이 메인 카드에 그대로 적용(충돌 없음)",
              "INTJ" in page.inner_text("#chipText") and page.inner_text(".card[data-id=\"light1\"] .lens-text").strip() == lens_intj,
              page.inner_text("#chipText"))
        check("새 12문항 결과 키는 아직 없음", page.evaluate(f"localStorage.getItem('{QUIZ_V2_KEY}')") is None)
        page.click("#mbtiChip")
        page.wait_for_timeout(200)
        check("유형 고르기 시트: 12문항 안내 버튼(4문항 검사 문구 없음)",
              "12문항" in page.inner_text("#toQuiz") and "4문항 검사" not in page.inner_text("#toQuiz"), page.inner_text("#toQuiz"))
        check("레거시 4문항 결과가 있으면 새 12문항 안내 표시",
              page.is_visible("#legacyNote") and "새 12문항으로 다시 골라 보세요" in page.inner_text("#legacyNote"), page.inner_text("#legacyNote"))
        page.click("#toQuiz")
        page.wait_for_timeout(200)
        check("12문항 화면 열림(1 / 12)", page.is_visible("#quizView") and page.is_hidden("#pickerView") and page.inner_text("#quizStep").strip() == "1 / 12", page.inner_text("#quizStep"))
        check("1번 문항 '이전 문항' 버튼 비활성", page.is_disabled("#quizPrev"))
        check("12문항 화면에 '정식 검사'·'공식 MBTI 검사' 표현 없음",
              not re.search(r"정식 검사|공식 MBTI", page.inner_text("body")))
        check("12문항 화면에 '가볍게 보는 참고용' 문구", "가볍게 보는 참고용" in page.inner_text("#quizView"))
        prog = page.evaluate("""() => ({role:document.getElementById('quizBar').getAttribute('role'),
            min:document.getElementById('quizBar').getAttribute('aria-valuemin'), max:document.getElementById('quizBar').getAttribute('aria-valuemax'),
            now:document.getElementById('quizBar').getAttribute('aria-valuenow'), label:document.getElementById('quizBar').getAttribute('aria-label')})""")
        check("진행 막대 role=progressbar · 최대 12 · 현재 1", prog["role"] == "progressbar" and prog["max"] == "12" and prog["now"] == "1", str(prog))

        def quiz_snapshot():
            return page.evaluate("""() => {
                const qv = document.getElementById('quizView');
                const fill = document.getElementById('quizBarFill').getBoundingClientRect();
                const track = document.getElementById('quizBar').getBoundingClientRect();
                const foot = document.querySelector('#quizPlay .quizfoot').getBoundingClientRect();
                const ans = Array.from(document.querySelectorAll('#quizAnswers .answer')).map(b => ({
                    letter: b.dataset.letter, text: b.querySelector('span').textContent.trim(),
                    pressed: b.getAttribute('aria-pressed'), top: Math.round(b.getBoundingClientRect().top),
                    h: Math.round(b.getBoundingClientRect().height) }));
                return {step: document.getElementById('quizStep').textContent.trim(), now: document.getElementById('quizBar').getAttribute('aria-valuenow'),
                    barRatio: track.width > 0 ? Math.round((fill.width / track.width) * 100) / 100 : 0, q: document.getElementById('quizQ').textContent.trim(),
                    ans, prevDisabled: document.getElementById('quizPrev').disabled,
                    prevH: Math.round(document.getElementById('quizPrev').getBoundingClientRect().height),
                    closeH: Math.round(document.getElementById('quizBack').getBoundingClientRect().height),
                    qvScroll: qv.scrollHeight, qvClient: qv.clientHeight, footBottom: Math.round(foot.bottom), vh: window.innerHeight };
            }""")

        observations = []
        all_heights = []

        def observe(i):
            exp = EXPECTED_QUIZ[i]
            snap = quiz_snapshot()
            display = list(reversed(exp["opts"])) if exp["flip"] else list(exp["opts"])
            got = [(a["letter"], a["text"]) for a in snap["ans"]]
            check(f"Q{i+1} 문항·보기 순서 일치(flip={exp['flip']})", snap["q"] == exp["q"] and got == display and len(snap["ans"]) == 2 and snap["ans"][0]["top"] < snap["ans"][1]["top"],
                  f"q={snap['q']!r} got={got!r}")
            check(f"Q{i+1} 진행 표시 {i+1} / 12 + 진행 막대", snap["step"] == f"{i+1} / 12" and snap["now"] == str(i+1)
                  and abs(snap["barRatio"] - round((i+1) / 12, 2)) <= 0.04, f"step={snap['step']} now={snap['now']} bar={snap['barRatio']}")
            check(f"Q{i+1} 모바일 390×844 한 화면에 들어옴(스크롤 없음)", snap["qvScroll"] <= snap["qvClient"] + 1 and snap["footBottom"] <= snap["vh"],
                  f"scroll={snap['qvScroll']} client={snap['qvClient']} footBottom={snap['footBottom']}")
            check(f"Q{i+1} 이전 문항 버튼 상태", snap["prevDisabled"] == (i == 0), str(snap["prevDisabled"]))
            observations.append({"i": i, "axis": exp["axis"], "q": snap["q"], "first": snap["ans"][0]["letter"],
                                 "order": [a["letter"] for a in snap["ans"]]})
            all_heights.extend([snap["prevH"], snap["closeH"]] + [a["h"] for a in snap["ans"]])
            return snap

        def click_answer(letter):
            page.click(f'#quizAnswers .answer[data-letter="{letter}"]')
            page.wait_for_timeout(120)

        for i in range(0, 5):
            observe(i)
            click_answer(DESIRED_QUIZ_ANSWERS[i])
        # Q6: 일부러 반대쪽(I)을 골랐다가 '이전 문항'으로 돌아와 E 로 바꾼다
        snap6 = observe(5)
        order6 = [a["letter"] for a in snap6["ans"]]
        click_answer("I")
        check("Q6 임시 선택 후 Q7(7 / 12)로 이동", page.inner_text("#quizStep").strip() == "7 / 12", page.inner_text("#quizStep"))
        page.click("#quizPrev")
        page.wait_for_timeout(150)
        back6 = quiz_snapshot()
        check("'이전 문항' → Q6(6 / 12)으로 복귀", back6["step"] == "6 / 12" and back6["q"] == EXPECTED_QUIZ[5]["q"], str(back6["step"]))
        check("'이전 문항' 왕복 시 Q6 보기 순서 고정", [a["letter"] for a in back6["ans"]] == order6, str([a["letter"] for a in back6["ans"]]))
        check("'이전 문항' 복귀 시 직전 선택 I 가 표시됨", next(a["pressed"] for a in back6["ans"] if a["letter"] == "I") == "true", str(back6["ans"]))
        click_answer("E")
        check("Q6 답을 E 로 바꾸면 Q7(7 / 12)로 진행", page.inner_text("#quizStep").strip() == "7 / 12", page.inner_text("#quizStep"))
        for i in range(6, 10):
            observe(i)
            click_answer(DESIRED_QUIZ_ANSWERS[i])
        # Q11: 일부러 F 를 골랐다가 Q12 에서 '이전 문항'으로 돌아와 T 로 바꾼다(TF 3:0 → 2:1 로 바뀜)
        snap11 = observe(10)
        order11 = [a["letter"] for a in snap11["ans"]]
        click_answer("F")
        check("Q11 임시 선택 후 Q12(12 / 12)로 이동", page.inner_text("#quizStep").strip() == "12 / 12", page.inner_text("#quizStep"))
        page.click("#quizPrev")
        page.wait_for_timeout(150)
        back11 = quiz_snapshot()
        check("'이전 문항' → Q11(11 / 12)으로 복귀", back11["step"] == "11 / 12" and back11["q"] == EXPECTED_QUIZ[10]["q"], str(back11["step"]))
        check("'이전 문항' 왕복 시 Q11 보기 순서 고정", [a["letter"] for a in back11["ans"]] == order11, str([a["letter"] for a in back11["ans"]]))
        check("'이전 문항' 복귀 시 직전 선택 F 가 표시됨", next(a["pressed"] for a in back11["ans"] if a["letter"] == "F") == "true", str(back11["ans"]))
        click_answer("T")
        check("Q11 답을 T 로 바꾸면 Q12(12 / 12)로 진행", page.inner_text("#quizStep").strip() == "12 / 12", page.inner_text("#quizStep"))
        observe(11)
        click_answer(DESIRED_QUIZ_ANSWERS[11])
        page.wait_for_timeout(250)

        # 배치·편향 검증
        axes_seq = [o["axis"] for o in observations]
        check("12문항 모두 관찰됨", len(observations) == 12, str(len(observations)))
        check("같은 축 문항이 연달아 나오는 경우 0건", all(a != b for a, b in zip(axes_seq, axes_seq[1:])), str(axes_seq))
        first_letters = [o["first"] for o in observations]
        pos_first = sum(1 for l in first_letters if l in ("E", "S", "T", "J"))
        check("E/S/T/J 보기가 첫 번째인 문항이 0도 12도 아님(섞임)", 0 < pos_first < 12, f"{pos_first}/12 {first_letters}")
        for axis in ("EI", "SN", "TF", "JP"):
            fl = [next(o["first"] for o in observations if o["i"] == k) for k in range(12) if EXPECTED_QUIZ[k]["axis"] == axis]
            pos = [l for l in fl if l in ("E", "S", "T", "J")]
            check(f"{axis} 축 3문항: 양쪽 순서 모두 존재(첫 보기 {fl})", 0 < len(pos) < 3, str(fl))
        check("12문항 버튼 터치 높이 모두 >= 44px", all(h >= 44 for h in all_heights), str(sorted(set(all_heights))))

        # 결과 화면
        res = page.evaluate("""() => {
            const qv = document.getElementById('quizView');
            const rows = Array.from(document.querySelectorAll('#quizAxes .axrow')).map(li => ({
                axis: li.dataset.axis, strength: li.dataset.strength,
                dom: li.querySelector('.axdom').textContent.trim(), vs: li.querySelector('.axvs').textContent.trim(),
                oth: li.querySelector('.axoth').textContent.trim(), badge: li.querySelector('.axbadge').textContent.trim(),
                note: (li.querySelector('.axnote') || {}).textContent || '' }));
            return {visible: !document.getElementById('quizResult').hidden, playHidden: document.getElementById('quizPlay').hidden,
                code: document.getElementById('quizResCode').textContent.trim(), nick: document.getElementById('quizResNick').textContent.trim(),
                sub: document.getElementById('quizResSub').textContent.trim(), rows, text: document.getElementById('quizResult').innerText,
                step: document.getElementById('quizStep').textContent.trim(), now: document.getElementById('quizBar').getAttribute('aria-valuenow'),
                qvScroll: qv.scrollHeight, qvClient: qv.clientHeight,
                btnHeights: Array.from(document.querySelectorAll('#quizResult button')).map(b => ({id:b.id, h:Math.round(b.getBoundingClientRect().height)})),
                chip: document.getElementById('chipText').textContent.trim(),
                lensText: document.querySelector('.card[data-id=\"light1\"] .lens-text').textContent.trim(),
                lensWho: document.querySelector('.card[data-id=\"light1\"] .lens-who').textContent.trim(),
                banned: /정식 검사|공식 MBTI/.test(document.body.innerText),
                ls: {type: localStorage.getItem('mbti_type'), source: localStorage.getItem('mbti_source'),
                     v2: localStorage.getItem('mbti_quiz_v2_result'), quiz_ei: localStorage.getItem('quiz_ei')} };
        }""")
        check("12문항 완료 → 결과 화면 표시(문항 화면 숨김)", res["visible"] and res["playHidden"])
        check("결과 유형 ESFJ · 사교적인 외교관", res["code"] == "ESFJ" and res["nick"] == "사교적인 외교관", f"{res['code']} {res['nick']}")
        check("결과 화면에 '가볍게 보는 참고용' 문구", "가볍게 보는 참고용" in res["text"], res["text"][:120])
        check("결과·본문에 '정식 검사'·'공식 MBTI 검사' 표현 없음", not res["banned"])
        check("결과 화면 진행 12 / 12 · 막대 100%", res["step"] == "12 / 12" and res["now"] == "12", f"{res['step']} {res['now']}")
        check("결과 화면 모바일 한 화면에 들어옴", res["qvScroll"] <= res["qvClient"] + 1, f"{res['qvScroll']} / {res['qvClient']}")
        check("결과 화면 버튼 터치 높이 >= 44px", all(b["h"] >= 44 for b in res["btnHeights"]), str(res["btnHeights"]))
        expected_rows = {
            "EI": ("E", "2 : 1", "I", "비슷해요", "반대쪽 I 성향도 조금 있어요"),
            "SN": ("S", "3 : 0", "N", "확실", ""),
            "TF": ("F", "2 : 1", "T", "비슷해요", "반대쪽 T 성향도 조금 있어요"),
            "JP": ("J", "3 : 0", "P", "확실", ""),
        }
        check("결과 축별 행 4개(EI·SN·TF·JP)", [r["axis"] for r in res["rows"]] == ["EI", "SN", "TF", "JP"], str([r["axis"] for r in res["rows"]]))
        for r in res["rows"]:
            d, vs, o, badge, note = expected_rows[r["axis"]]
            check(f"축 {r['axis']} 기울기 {d} {vs} {o} → {badge}" + (" + 반대쪽 안내" if note else ""),
                  (r["dom"], r["vs"], r["oth"], r["badge"], r["note"].strip()) == (d, vs, o, badge, note),
                  str(r))
        check("2:1 축에는 반대쪽 성향 안내 포함, 3:0 축은 안내 없음",
              all((r["note"].strip() != "") == (r["vs"] == "2 : 1") for r in res["rows"]), str(res["rows"]))
        try:
            v2 = json.loads(res["ls"]["v2"] or "null")
        except Exception:
            v2 = None
        check("localStorage mbti_type=ESFJ · mbti_source=quiz12 (새 버전 키 연동)", res["ls"]["type"] == "ESFJ" and res["ls"]["source"] == "quiz12", str(res["ls"])[:160])
        check("localStorage mbti_quiz_v2_result: version 2 · type ESFJ · 최종 응답 배열 일치",
              isinstance(v2, dict) and v2.get("version") == 2 and v2.get("type") == "ESFJ" and v2.get("answers") == DESIRED_QUIZ_ANSWERS,
              str(v2)[:300])
        check("localStorage mbti_quiz_v2_result 축별 집계(3:0 확실 / 2:1 비슷해요)",
              isinstance(v2, dict) and [(a.get("axis"), a.get("dominant"), a.get("dominantCount"), a.get("otherCount"), a.get("strength")) for a in v2.get("axes", [])]
              == [("EI", "E", 2, 1, "비슷해요"), ("SN", "S", 3, 0, "확실"), ("TF", "F", 2, 1, "비슷해요"), ("JP", "J", 3, 0, "확실")],
              str(v2)[:300])
        check("레거시 키 quiz_ei 는 덮어쓰지 않음", res["ls"]["quiz_ei"] == "E", str(res["ls"]["quiz_ei"]))
        check("12문항 완료 즉시 메인 칩·카드 한 줄이 ESFJ 로 반영", "ESFJ" in res["chip"] and res["lensWho"] == "ESFJ" and res["lensText"] == lens_esfj,
              f"{res['chip']} / {res['lensWho']} / {res['lensText'][:40]}")

        # 다시 해 보기 → 처음부터, 뒤로 가기 → 유형 고르기(레거시 안내는 이제 숨김)
        page.click("#quizAgain")
        page.wait_for_timeout(150)
        check("'다시 해 보기' → Q1(1 / 12)부터 새로 시작", page.is_visible("#quizPlay") and page.is_hidden("#quizResult") and page.inner_text("#quizStep").strip() == "1 / 12")
        check("'다시 해 보기' 후 이전 선택 표시 없음", page.evaluate("Array.from(document.querySelectorAll('#quizAnswers .answer')).every(b => b.getAttribute('aria-pressed') === 'false')") )
        page.click("#quizBack")
        page.wait_for_timeout(150)
        check("12문항 뒤 '유형 고르기로' → 유형 시트 열림 · 레거시 안내 숨김", page.is_visible("#pickerView") and page.is_hidden("#legacyNote"))
        page.click("#pickerBack")
        page.wait_for_timeout(100)
        page.reload(wait_until="load")
        check("새로고침 후 ESFJ 유지(칩 + 카드 한 줄)",
              "ESFJ" in page.inner_text("#chipText") and page.inner_text(".card[data-id=\"light1\"] .lens-text").strip() == lens_esfj,
              page.inner_text("#chipText"))
        page.click("#mbtiChip")
        page.wait_for_timeout(150)
        check("새로고침 뒤 유형 시트에 레거시 안내 없음", page.is_hidden("#legacyNote"))
        check("12문항·레거시 흐름 콘솔 오류 0 / 예외 0 / 4xx 0", not (errs_q["console"] or errs_q["pageerror"] or errs_q["bad"]),
              str(errs_q["console"][:2] + errs_q["pageerror"][:2] + errs_q["bad"][:2]))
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
        page.click("#mbtiChip")
        page.wait_for_timeout(150)
        check("다크(새 localStorage): 레거시 4문항 안내 숨김", page.is_hidden("#legacyNote"))
        page.click("#toQuiz")
        page.wait_for_timeout(150)
        check("다크: 12문항 화면 1 / 12 열림 · 가로 넘침 없음", page.inner_text("#quizStep").strip() == "1 / 12" and overflow_ok(page))
        page.click("#quizBack")
        page.wait_for_timeout(100)
        page.click("#pickerBack")
        page.wait_for_timeout(100)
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
        check("데스크톱: 펼친 뒤 버튼 disabled + 끝 안내", page.is_disabled("#moreBtn") and page.inner_text("#moreLabel").strip() == MORE_END_TEXT,
              page.inner_text("#moreLabel"))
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
