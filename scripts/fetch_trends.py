#!/usr/bin/env python3
"""MBTI 이슈 브리핑 — Google Trends 한국 일간 RSS 후보 수집기

안 A(2026-12-26 3인 합의 · 두키 승인)의 수집 경로 ①:
  구글 트렌드 한국 일간 RSS  https://trends.google.com/trending/rss?geo=KR
  (로그인·API 키 없이 무료, stdlib urllib + xml.etree.ElementTree 만 사용)

이 스크립트가 하는 일
  · RSS에서 오늘(또는 --date)의 인기 검색어와 '관련 보도 링크'만 뽑는다.
  · <ht:picture> · <ht:news_item_picture> 이미지 주소는 읽지도, 저장하지도, 출력하지도 않는다.
  · 후보마다 기본 안전 필터(사건·사고 피해자, 정치·조롱, 루머, 미성년자 등)와
    '출처 2곳 이상 교차 확인' 표시를 붙여 사람이 고르기 쉽게 정리한다.
  · 후보가 빈 날을 대비한 요일 테마 풀(data/fallback_themes.json)에서 오늘 요일의
    대체 주제도 함께 보여 준다.

이 스크립트는 후보만 모읍니다. 카드 채택·요약·발행은 사람(또는 편집 단계)이 하고,
가벼운 주제는 반드시 기사화된 화제만, 출처 2곳 이상 교차 확인된 것만 씁니다.

사용법
  python3 scripts/fetch_trends.py                     # 오늘(KST) 수집 → data/trends/YYYY-MM-DD.json 저장
  python3 scripts/fetch_trends.py --date 2026-12-26   # 날짜 지정
  python3 scripts/fetch_trends.py --no-save           # 파일 저장 없이 화면에만 출력
  python3 scripts/fetch_trends.py --out data/trends/custom.json
  python3 scripts/fetch_trends.py --only-safe         # 안전 필터를 통과한 후보만 출력
  python3 scripts/fetch_trends.py --url <RSS 주소>    # 다른 지역/피드로 시험
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
THEMES_PATH = DATA_DIR / "fallback_themes.json"
TRENDS_DIR = DATA_DIR / "trends"

DEFAULT_URL = "https://trends.google.com/trending/rss?geo=KR"
UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"
)
HT_NS = "https://trends.google.com/trending/rss"
NS = {"ht": HT_NS}
WEEKDAYS = ["월", "화", "수", "목", "금", "토", "일"]
KST = dt.timezone(dt.timedelta(hours=9))

# 기본 안전 필터 — 3인 합의 안전선(사건·사고 피해자, 정치·집단 조롱, 루머, 미성년자, 사적 이슈)의 1차 거름망.
# 걸리면 자동 탈락이 아니라 '사람이 특히 조심해서 봐야 할 후보' 표시다.
SAFETY_KEYWORDS = [
    "사망", "숨진", "숨졌", "숨지", "시신", "유족", "사인", "별세", "부고",
    "살인", "살해", "성폭행", "성추행", "추행", "성범죄", "음주운전", "만취", "음주",
    "마약", "약물", "구속", "기소", "약식기소", "벌금", "재판", "항소", "항소심", "선고", "법원", "검찰", "경찰",
    "탄핵", "대통령", "여당", "야당", "정당", "국회", "정치", "장관", "대법원", "헌재",
    "미성년", "중학생", "고등학생", "초등학생", "아동", "학생", "어린이",
    "루머", "열애설", "이혼", "사생활", "고인", "투병", "암", "자살", "극단적", "도박", "사기",
    "음란", "몰카", "불법촬영", "협찬", "광고", "홍보",
]


def fetch_rss(url: str, timeout: int = 20) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def parse_rss(data: bytes) -> list[dict]:
    """RSS → 후보 목록. ht:picture 계열 이미지 태그는 아예 읽지 않는다."""
    root = ET.fromstring(data)
    channel = root.find("channel")
    if channel is None:
        raise ValueError("RSS에 channel 이 없습니다")
    out: list[dict] = []
    for idx, item in enumerate(channel.findall("item"), start=1):
        title = (item.findtext("title") or "").strip()
        traffic = (item.findtext("ht:approx_traffic", namespaces=NS) or "").strip()
        pub = (item.findtext("pubDate") or "").strip()
        news: list[dict] = []
        for n in item.findall("ht:news_item", NS):
            n_title = (n.findtext("ht:news_item_title", namespaces=NS) or "").strip()
            n_url = (n.findtext("ht:news_item_url", namespaces=NS) or "").strip()
            n_src = (n.findtext("ht:news_item_source", namespaces=NS) or "").strip()
            # ht:news_item_picture 는 읽지 않는다(이미지 복사 금지).
            if n_title or n_url:
                news.append({"source": n_src, "title": n_title, "url": n_url})
        sources = sorted({n["source"] for n in news if n["source"]})
        probe = " ".join([title] + [n["title"] for n in news])
        flags = [kw for kw in SAFETY_KEYWORDS if kw in probe]
        out.append(
            {
                "rank": idx,
                "title": title,
                "approx_traffic": traffic,
                "pub_date": pub,
                "news": news,
                "news_count": len(news),
                "distinct_sources": sources,
                "crosscheck_2plus": len(sources) >= 2,
                "safety_flags": flags,
                "safe": not flags,
            }
        )
    return out


def load_fallback_theme(date_str: str) -> dict:
    try:
        data = json.loads(THEMES_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    wd = WEEKDAYS[dt.date.fromisoformat(date_str).weekday()]
    theme = (data.get("themes") or {}).get(wd) or {}
    return {"weekday": wd, **theme}


def main() -> int:
    ap = argparse.ArgumentParser(description="Google Trends 한국 일간 RSS 후보 수집 (무료 · stdlib)")
    ap.add_argument("--url", default=DEFAULT_URL, help=f"RSS 주소 (기본 {DEFAULT_URL})")
    ap.add_argument("--date", default=None, help="파일 이름·요일 기준 날짜 YYYY-MM-DD (기본: 오늘 KST)")
    ap.add_argument("--out", default=None, help="저장 경로 (기본 data/trends/YYYY-MM-DD.json)")
    ap.add_argument("--no-save", action="store_true", help="파일로 저장하지 않고 출력만")
    ap.add_argument("--only-safe", action="store_true", help="안전 필터를 통과한 후보만 출력")
    args = ap.parse_args()

    date_str = args.date or dt.datetime.now(KST).date().isoformat()
    try:
        dt.date.fromisoformat(date_str)
    except ValueError:
        print(f"--date 형식이 YYYY-MM-DD 가 아닙니다: {date_str}", file=sys.stderr)
        return 1

    try:
        raw = fetch_rss(args.url)
        items = parse_rss(raw)
    except Exception as exc:  # 네트워크·파싱 실패는 0이 아닌 코드로 알린다
        print(f"Google Trends RSS 수집 실패: {exc}", file=sys.stderr)
        return 1

    theme = load_fallback_theme(date_str)
    safe_items = [it for it in items if it["safe"]]
    cross_items = [it for it in items if it["crosscheck_2plus"]]
    shown = safe_items if args.only_safe else items

    print(f"Google Trends KR RSS · {date_str}({theme.get('weekday', '?')}) · 후보 {len(items)}건 "
          f"(안전 필터 통과 {len(safe_items)}건 · 출처 2곳+ 교차 확인 {len(cross_items)}건)")
    print(f"  feed: {args.url}")
    if theme.get("name"):
        print(f"  요일 테마 fallback · {theme['weekday']}요일 · {theme['name']}: " + ", ".join(theme.get("topics") or []))
    print()
    for it in shown:
        cross = f"출처 {len(it['distinct_sources'])}곳(교차 확인 OK)" if it["crosscheck_2plus"] else "출처 1곳(교차 확인 필요)"
        safe = "안전" if it["safe"] else "주의:" + ",".join(it["safety_flags"])
        print(f"{it['rank']:2d}. [{it['approx_traffic'] or '-'}] {it['title']} · 뉴스 {it['news_count']}건 · {cross} · {safe}")
        for n in it["news"]:
            print(f"      - {n['source'] or '?'} | {n['title']} | {n['url']}")
    print()
    print("이미지(ht:picture·ht:news_item_picture)는 읽지도 저장하지도 않았습니다. 본문·사진 복사 금지 — 자체 요약 2문장 + 원문 링크만.")

    out_path = Path(args.out) if args.out else (TRENDS_DIR / f"{date_str}.json")
    record = {
        "date": date_str,
        "weekday": theme.get("weekday"),
        "fetched_at": dt.datetime.now(KST).isoformat(timespec="seconds"),
        "source_url": args.url,
        "count": len(items),
        "safe_count": len(safe_items),
        "crosscheck_2plus_count": len(cross_items),
        "images_ignored": True,
        "fallback_theme": theme,
        "items": items,
    }
    if not args.no_save:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"저장: {out_path.relative_to(ROOT) if out_path.is_relative_to(ROOT) else out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
