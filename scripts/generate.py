#!/usr/bin/env python3
"""MBTI 이슈 브리핑 — 정적 페이지 빌더

data/YYYY-MM-DD.json (하루치, 검증된 기사 6건 + 오늘의 2택 투표)을 읽어 아래를 만듭니다.
  ·  YYYY-MM-DD/index.html   날짜별 아카이브 페이지 (/YYYY-MM-DD/)
  ·  index.html               루트(/) — 가장 최근 에디션
  ·  sitemap.xml              루트 + 모든 날짜 페이지 + privacy.html

사용법:
  python3 scripts/generate.py                 # 모든 날짜 빌드 + 루트 갱신
  python3 scripts/generate.py --date 2026-12-26
  python3 scripts/generate.py --allow-missing-audio   # 오디오 생성 전 레이아웃 확인용

검증에 실패하면 0이 아닌 코드로 종료합니다(CI에서 배포를 건너뛰게 하는 fail-safe).
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
import sys
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
TEMPLATE_PATH = Path(__file__).resolve().parent / "template.html"

TYPES = [
    "INTJ", "INTP", "ENTJ", "ENTP",
    "INFJ", "INFP", "ENFJ", "ENFP",
    "ISTJ", "ISFJ", "ESTJ", "ESFJ",
    "ISTP", "ISFP", "ESTP", "ESFP",
]
WEEKDAYS = ["월", "화", "수", "목", "금", "토", "일"]

# 안 A(2026-12-26 3인 합의 · 두키 승인) 구성:
#   ①가벼운 소셜·생활 ②가벼운 문화·콘텐츠 → ③핵심 시사(생활경제) ④핵심 시사(사회·IT/정치 중립)
#   → ⑤유연(연말·공감) ⑥유연(생활 트렌드)
# 가벼운 주제가 맨 위, 핵심 시사가 가운데, 유연 주제가 아래. 기본 노출은 맨 앞 3장.
CATEGORIES = {
    "light": {"label": "가벼운 소셜 · 생활", "short": "소셜·생활", "tag_class": "tag-light", "neutral": False},
    "culture": {"label": "가벼운 문화 · 콘텐츠", "short": "문화·콘텐츠", "tag_class": "tag-culture", "neutral": False},
    "eco": {"label": "핵심 · 생활경제", "short": "생활경제", "tag_class": "tag-eco", "neutral": False},
    "soc": {"label": "핵심 · 사회", "short": "사회", "tag_class": "tag-soc", "neutral": False},
    "pol": {"label": "정치 · 중립 공통", "short": "정치", "tag_class": "tag-pol", "neutral": True},
    "flex": {"label": "유연 · 연말 공감", "short": "연말 공감", "tag_class": "tag-flex", "neutral": False},
    "life": {"label": "유연 · 생활 트렌드", "short": "생활 트렌드", "tag_class": "tag-life", "neutral": False},
}

LIGHT_FAMILY = ("light", "culture")
CORE_FAMILY = ("eco", "soc", "pol")
FLEX_FAMILY = ("flex", "life")
CROSSCHECK_REQUIRED = ("light", "culture", "flex", "life")  # 기사화된 소셜·트렌드: 출처 2곳 이상 교차 확인
TOTAL_ITEMS = 6
DEFAULT_ITEMS = 3
POLL_AXES = {"T/F": ("T", "F"), "J/P": ("J", "P")}


# ────────────────────────────────────────────── helpers
def edition_label(date_str: str) -> str:
    d = dt.date.fromisoformat(date_str)
    return f"{d.year}.{d.month:02d}.{d.day:02d} ({WEEKDAYS[d.weekday()]})"


def ko_date_label(date_str: str) -> str:
    d = dt.date.fromisoformat(date_str)
    return f"{d.month}월 {d.day}일 {WEEKDAYS[d.weekday()]}요일"


def e(text: str) -> str:
    return html.escape(str(text), quote=True)


# ────────────────────────────────────────────── validation
def validate(edition: dict, path: Path, allow_missing_audio: bool) -> list[str]:
    errs: list[str] = []
    date = edition.get("date")
    if not isinstance(date, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        errs.append(f"{path.name}: date가 YYYY-MM-DD 형식이 아님")
        return errs
    if path.stem != date:
        errs.append(f"{path.name}: 파일명 날짜와 date({date}) 불일치")

    site_base = edition.get("siteBase", "")
    if not (isinstance(site_base, str) and site_base.startswith("https://")):
        errs.append(f"{date}: siteBase가 https:// 로 시작해야 함 (현재: {site_base!r})")

    audio = edition.get("audio") or {}
    if not audio.get("dir") or not audio.get("intro"):
        errs.append(f"{date}: audio.dir / audio.intro 누락")

    items = edition.get("items") or []
    if len(items) != TOTAL_ITEMS:
        errs.append(f"{date}: 기사는 정확히 {TOTAL_ITEMS}건이어야 함 (현재 {len(items)}건)")

    counts = {k: 0 for k in CATEGORIES}
    defects = 0
    seen_ids: set[str] = set()
    audio_dir = ROOT / audio.get("dir", "")
    if audio.get("intro") and not allow_missing_audio and not (audio_dir / audio["intro"]).is_file():
        errs.append(f"{date}: 인트로 오디오 누락 → {audio_dir / audio['intro']}")
    if audio.get("outro") and not allow_missing_audio and not (audio_dir / audio["outro"]).is_file():
        errs.append(f"{date}: 아웃트로 오디오 누락 → {audio_dir / audio['outro']}")
    if audio.get("daily") and not allow_missing_audio and not (ROOT / audio["daily"]).is_file():
        errs.append(f"{date}: 하루 합본 오디오 누락 → {ROOT / audio['daily']}")

    for it in items:
        iid = it.get("id", "?")
        cat = it.get("category")
        if cat not in CATEGORIES:
            errs.append(f"{date}/{iid}: 알 수 없는 category {cat!r}")
            continue
        counts[cat] += 1
        if iid in seen_ids:
            errs.append(f"{date}/{iid}: id 중복")
        seen_ids.add(iid)

        for field in ("title", "summary", "source", "published", "url", "audio"):
            if not isinstance(it.get(field), str) or not it.get(field, "").strip():
                errs.append(f"{date}/{iid}: {field} 누락")
        url = it.get("url", "")
        if not url.startswith("https://") or "example.com" in url:
            errs.append(f"{date}/{iid}: url이 검증된 https 주소가 아님 → {url!r}")
        # 본문·사진을 복사하지 않으려 요약/제목에 HTML 태그를 허용하지 않는다
        for field in ("title", "summary"):
            if re.search(r"[<>]", it.get(field, "")):
                errs.append(f"{date}/{iid}: {field}에 꺾쇠(<, >) 금지")
        for rel in it.get("related", []) or []:
            rurl = rel.get("url", "")
            if not rurl.startswith("https://") or "example.com" in rurl:
                errs.append(f"{date}/{iid}: related url이 검증된 https 주소가 아님 → {rurl!r}")
            if not rel.get("label"):
                errs.append(f"{date}/{iid}: related link label 누락(원문 사이트명을 적을 것)")

        if it.get("audio") and not allow_missing_audio and not (audio_dir / it["audio"]).is_file():
            errs.append(f"{date}/{iid}: 오디오 파일 누락 → {audio_dir / it['audio']}")

        lens = it.get("lens")
        if CATEGORIES[cat]["neutral"]:
            # 중립 규칙: 정치 기사에는 MBTI 한 줄이 있으면 안 된다
            if lens not in (None, {}, ""):
                errs.append(f"{date}/{iid}: 정치(중립 공통) 기사에는 lens를 넣을 수 없음")
        else:
            if not isinstance(lens, dict):
                errs.append(f"{date}/{iid}: 사회·경제 기사에는 16유형 lens가 필요함")
            else:
                missing = [t for t in TYPES if not str(lens.get(t, "")).strip()]
                extra = [t for t in lens if t not in TYPES]
                if missing:
                    errs.append(f"{date}/{iid}: lens에 빠진 유형 {missing}")
                if extra:
                    errs.append(f"{date}/{iid}: lens에 알 수 없는 유형 {extra}")
                for t in TYPES:
                    if re.search(r"[<>]", str(lens.get(t, ""))):
                        errs.append(f"{date}/{iid}: lens[{t}]에 꺾쇠(<, >) 금지")

        if it.get("default") is True:
            defects += 1

        # 가벼운·유연 카드는 기사화된 소셜/트렌드 주제 → 출처 2곳 이상 교차 확인
        if cat in CROSSCHECK_REQUIRED:
            src_urls = {url} | {rel.get("url") for rel in (it.get("related") or []) if rel.get("url")}
            if len(src_urls) < 2:
                errs.append(f"{date}/{iid}: {CATEGORIES[cat]['short']} 카드는 출처 2곳 이상(교차 확인) 필요 (현재 {len(src_urls)}곳)")

    # ── 안 A 구성 검증: 가벼운 2(L) → 핵심 시사 2(C) → 유연 2(F), 기본 노출은 맨 앞 3장 ──
    if len(items) == TOTAL_ITEMS:
        fam = []
        for it in items:
            cat = it.get("category")
            fam.append("L" if cat in LIGHT_FAMILY else "C" if cat in CORE_FAMILY else "F" if cat in FLEX_FAMILY else "?")
        fam_str = "".join(fam)
        if fam_str != "LLCCFF":
            errs.append(f"{date}: 카드 순서는 가벼운 2(L)→핵심 시사 2(C)→유연 2(F) 여야 함 (현재 {fam_str})")
        else:
            if set(i.get("category") for i in items[0:2]) != set(LIGHT_FAMILY):
                errs.append(f"{date}: 맨 위 2장은 가벼운 소셜·생활(light)과 가벼운 문화·콘텐츠(culture) 각 1건이어야 함")
            if items[2].get("category") != "eco":
                errs.append(f"{date}: 핵심 시사 1(③)은 생활경제(eco)여야 함")
            if items[3].get("category") not in ("soc", "pol"):
                errs.append(f"{date}: 핵심 시사 2(④)는 사회(soc) 또는 정치 중립 공통(pol)이어야 함")
            if set(i.get("category") for i in items[4:6]) != set(FLEX_FAMILY):
                errs.append(f"{date}: 아래 2장은 유연 카드(flex·life) 각 1건이어야 함")
        default_flags = [it.get("default") is True for it in items]
        if default_flags != [True, True, True, False, False, False]:
            errs.append(f"{date}: 기본 노출(default)은 맨 앞 3장(가벼운 2 + 핵심 시사 1)이어야 함 (현재 {default_flags})")
    elif defects != DEFAULT_ITEMS:
        errs.append(f"{date}: default(기본 노출) 기사는 {DEFAULT_ITEMS}건이어야 함 (현재 {defects}건)")

    validate_poll(edition, date, errs)
    validate_hero(edition, date, errs)
    return errs


def validate_hero(edition: dict, date: str, errs: list[str]) -> None:
    """첫 화면 2줄 리드(hero) 검증 — 선택 항목. 있으면 날짜·카드와 같은 톤의 짧은 문장이어야 함."""
    hero = edition.get("hero")
    if hero is None:
        return
    if not isinstance(hero, dict):
        errs.append(f"{date}: hero는 line1·line2를 담은 객체여야 함")
        return
    for field, limit in (("line1", 90), ("line2", 90)):
        v = hero.get(field)
        if not isinstance(v, str) or not v.strip():
            errs.append(f"{date}: hero.{field} 누락")
        else:
            if re.search(r"[<>]", v):
                errs.append(f"{date}: hero.{field}에 꺾쇠(<, >) 금지")
            if len(v) > limit:
                errs.append(f"{date}: hero.{field}가 너무 길음 ({len(v)}자 > {limit}자)")


def hero_lines(edition: dict) -> tuple[str, str]:
    """첫 화면 2줄 리드 — data의 hero 값 → 없으면 검증된 카드·투표 문구에서 만든다."""
    hero = edition.get("hero") or {}
    poll = edition.get("daily_poll") or {}
    axis = poll.get("axis", "T/F")
    line1 = str(hero.get("line1", "")).strip()
    line2 = str(hero.get("line2", "")).strip()
    if not line1:
        core = next((it for it in edition.get("items", []) if it.get("category") == "eco"), None)
        line1 = str(core.get("title", "")).strip() if core else ""
    if not line2:
        prompt = str(poll.get("prompt", "")).strip()
        short = prompt if len(prompt) <= 44 else prompt[:43].rstrip() + "…"
        line2 = f"오늘의 {axis} 2택 · {short}"
    return line1, line2


def validate_poll(edition: dict, date: str, errs: list[str]) -> None:
    """오늘의 2택 투표 검증: 서버 없는 1일 1개, 가짜 집계(퍼센트) 금지."""
    poll = edition.get("daily_poll")
    if not isinstance(poll, dict):
        errs.append(f"{date}: daily_poll(오늘의 2택 투표) 누락")
        return
    axis = poll.get("axis")
    if axis not in POLL_AXES:
        errs.append(f"{date}: daily_poll.axis는 {' / '.join(POLL_AXES)} 중 하나여야 함 (현재 {axis!r})")
    for field in ("id", "kicker", "prompt"):
        if not isinstance(poll.get(field), str) or not poll.get(field, "").strip():
            errs.append(f"{date}: daily_poll.{field} 누락")
    opts = poll.get("options") or []
    if not isinstance(opts, list) or len(opts) != 2:
        errs.append(f"{date}: daily_poll.options는 정확히 2개여야 함 (현재 {len(opts) if isinstance(opts, list) else '?'}개)")
        opts = []
    if axis in POLL_AXES and opts:
        keys = [o.get("key") for o in opts]
        if keys != list(POLL_AXES[axis]):
            errs.append(f"{date}: daily_poll.options key는 {POLL_AXES[axis]} 순서여야 함 (현재 {keys})")
    for o in opts:
        for field in ("key", "label", "comment"):
            if not isinstance(o.get(field), str) or not o.get(field, "").strip():
                errs.append(f"{date}: daily_poll option {o.get('key', '?')}: {field} 누락")
    poll_text = " ".join(str(poll.get(k, "")) for k in ("kicker", "prompt")) + " " + " ".join(
        f"{o.get('label', '')} {o.get('comment', '')}" for o in opts if isinstance(o, dict)
    )
    if "%" in poll_text or "％" in poll_text:
        errs.append(f"{date}: daily_poll 문구에 퍼센트(%) 금지 — 서버 없는 MVP에서 가짜 집계를 만들지 않는다")
    if re.search(r"[<>]", poll_text):
        errs.append(f"{date}: daily_poll 문구에 꺾쇠(<, >) 금지")


def render_poll(poll: dict) -> str:
    opts = poll.get("options") or []
    btns = []
    for o in opts:
        key = o["key"]
        cls = "pollopt pollopt-t" if key == "T" else "pollopt pollopt-f" if key == "F" else "pollopt"
        btns.append(
            f'        <button type="button" class="{cls}" data-choice="{e(key)}" aria-pressed="false">\n'
            f'          <span class="pkey" aria-hidden="true">{e(key)}</span>\n'
            f'          <span class="plbl">{e(o["label"])}</span>\n'
            f'        </button>'
        )
    axis = poll.get("axis", "T/F")
    k1, k2 = POLL_AXES.get(axis, ("T", "F"))
    return (
        '  <section class="poll" id="poll" aria-labelledby="pollQ">\n'
        '    <div class="pollhead">\n'
        f'      <span class="pollkicker">{e(poll["kicker"])}</span>\n'
        '      <span class="pollhint">정답 없는 1일 1질문</span>\n'
        '    </div>\n'
        f'    <h2 class="pollq" id="pollQ">{e(poll["prompt"])}</h2>\n'
        '    <div class="pollopts" id="pollOpts" role="group" aria-label="오늘의 2택 선택">\n'
        + "\n".join(btns) + "\n"
        '    </div>\n'
        f'    <p class="pollteaser" id="pollTeaser">골라 보면 <b>{e(k1)}</b> · <b>{e(k2)}</b> 두 쪽 해설이 열려요</p>\n'
        '    <div class="pollresult" id="pollResult" role="status" aria-live="polite" hidden>\n'
        '      <p class="pollmy" id="pollMy"></p>\n'
        '      <div id="pollComments"></div>\n'
        '      <div class="pollacts">\n'
        '        <button type="button" class="pollbtn" id="pollCopy">내 선택 복사하기</button>\n'
        '        <button type="button" class="pollbtn ghost" id="pollReset">선택 바꾸기</button>\n'
        '      </div>\n'
        '    </div>\n'
        '    <div class="pollfoot">\n'
        '      <p class="pollnote">익명 집계·퍼센트 없음 · 선택은 이 기기에만 저장돼요</p>\n'
        '      <details class="polldetail">\n'
        '        <summary>자세히</summary>\n'
        '        <p>선택은 이 기기 브라우저(localStorage)에만 저장되고 서버로 보내지 않아요. 두 해설은 가볍게 보는 MBTI 관점이에요.</p>\n'
        '      </details>\n'
        '    </div>\n'
        '  </section>'
    )


# ────────────────────────────────────────────── rendering
def render_card(it: dict) -> str:
    cat = CATEGORIES[it["category"]]
    is_default = it.get("default") is True
    classes = "card" if is_default else "card extra"
    hidden = "" if is_default else " hidden"

    links = [
        '<span class="clabel">출처</span>',
        f'<a href="{e(it["url"])}" target="_blank" rel="noopener noreferrer">'
        f'{e(it["source"])} 원문 <span aria-hidden="true">↗</span></a>'
    ]
    for rel in it.get("related", []) or []:
        links.append(
            f'<a href="{e(rel["url"])}" target="_blank" rel="noopener noreferrer">'
            f'{e(rel["label"])} <span aria-hidden="true">↗</span></a>'
        )

    lens_html = ""
    if not cat["neutral"]:
        # 가벼운·핵심·유연 카드에 유형 한 줄 자리. 유형은 JS가 채운다(정치 중립 카드에는 이 요소 자체가 없다).
        lens_html = (
            f'\n    <p class="lens" data-lens="{e(it["id"])}" hidden>'
            f'<span class="lens-who"></span><span class="lens-text"></span></p>'
        )

    return (
        f'    <article class="{classes}" data-id="{e(it["id"])}" data-cat="{e(it["category"])}" '
        f'data-cat-label="{e(cat["short"])}" data-audio="{e(it["audio"])}"{hidden}>\n'
        f'      <div class="chead">\n'
        f'        <span class="tag {cat["tag_class"]}">{e(cat["label"])}</span>\n'
        f'        <span class="src">{e(it["source"])} · {e(it["published"])}</span>\n'
        f'      </div>\n'
        f'      <h2 class="ctitle">{e(it["title"])}</h2>\n'
        f'      <p class="csum">{e(it["summary"])}</p>{lens_html}\n'
        f'      <div class="clinks">{"".join(links)}</div>\n'
        f'    </article>'
    )


def render_page(edition: dict, template: str, is_root: bool, og_daily: bool = False) -> str:
    date = edition["date"]
    label = edition_label(date)
    site_base = edition["siteBase"].rstrip("/")
    prefix = "" if is_root else "../"
    canonical = f"{site_base}/" if is_root else f"{site_base}/{date}/"
    # 루트(/)는 고정 브랜드 카드(og-image.png), 날짜 페이지는 오늘의 T/F 질문 카드(og/YYYY-MM-DD.png).
    if not is_root and og_daily:
        og_image = f"{site_base}/og/{date}.png"
    else:
        og_image = f"{site_base}/og-image.png"

    defaults = [it for it in edition["items"] if it.get("default") is True]
    extras = [it for it in edition["items"] if it.get("default") is not True]
    cards_html = "\n".join(render_card(it) for it in defaults + extras)
    poll_html = render_poll(edition["daily_poll"])
    hero1, hero2 = hero_lines(edition)

    payload = {
        "date": date,
        "label": label,
        "audio": edition["audio"],
        "poll": edition["daily_poll"],
        "items": [
            {"id": it["id"], "category": it["category"], "lens": it.get("lens")}
            for it in edition["items"]
        ],
    }
    data_json = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

    page_title = f"MBTI 이슈 브리핑 · {label} — 아침 3분 오디오, 오늘 한 줄"
    page_desc = (
        f"{label} 아침 업데이트. 가벼운 소셜·생활 2건, 핵심 시사 2건, 유연 2건을 내 MBTI 유형 한 줄과 함께. "
        "오늘의 2택 투표와 AI가 요약한 3분 오디오로 가볍게 시작하세요."
    )
    home_link = "" if is_root else '<a href="../index.html">최신 브리핑 보기</a>'

    # 공유 카드 제목·설명: 날짜 페이지는 오늘의 T/F 질문 카드(og/YYYY-MM-DD.png)와 같은 내용으로 맞춘다.
    poll = edition["daily_poll"]
    axis = poll.get("axis", "T/F")
    og_title = page_title
    og_desc = page_desc
    og_alt = f"MBTI 이슈 브리핑 {label} — 아침 3분 오디오 · 오늘 한 줄"
    if not is_root:
        k1, k2 = POLL_AXES.get(axis, ("T", "F"))
        opt_labels = {o.get("key"): o.get("label", "") for o in (poll.get("options") or [])}
        og_title = f"MBTI 이슈 브리핑 · {label} — 오늘의 {axis} 2택"
        og_desc = (
            f"{poll.get('prompt', '')} {k1} · {opt_labels.get(k1, '')} / {k2} · {opt_labels.get(k2, '')}"
        )
        og_alt = f"MBTI 이슈 브리핑 {label} — 오늘의 {axis} 2택: {poll.get('prompt', '')}"

    replacements = {
        "{{PAGE_TITLE}}": e(page_title),
        "{{PAGE_DESC}}": e(page_desc),
        "{{OG_TITLE}}": e(og_title),
        "{{OG_DESC}}": e(og_desc),
        "{{OG_ALT}}": e(og_alt),
        "{{CANONICAL}}": e(canonical),
        "{{OG_IMAGE}}": e(og_image),
        "{{HERO_LINE1}}": e(hero1),
        "{{HERO_LINE2}}": e(hero2),
        "{{EDITION_DATE}}": e(date),
        "{{EDITION_LABEL}}": e(label),
        "{{EDITION_ROOT}}": "true" if is_root else "false",
        "{{PREFIX}}": prefix,
        "{{CARDS_HTML}}": cards_html,
        "{{POLL_HTML}}": poll_html,
        "{{HOME_LINK}}": home_link,
        "{{DATA_JSON}}": data_json,
    }
    out = template
    for k, v in replacements.items():
        out = out.replace(k, v)
    leftover = re.findall(r"\{\{[A-Z_]+\}\}", out)
    if leftover:
        raise SystemExit(f"템플릿에 치환되지 않은 토큰이 남음: {sorted(set(leftover))}")
    return out


def render_sitemap(editions: list[dict]) -> str:
    site_base = editions[-1]["siteBase"].rstrip("/")
    bases = {ed["siteBase"].rstrip("/") for ed in editions}
    if len(bases) != 1:
        raise SystemExit(f"에디션마다 siteBase가 다릅니다: {sorted(bases)}")
    latest = editions[-1]["date"]
    rows = [
        f"  <url>\n    <loc>{xml_escape(site_base)}/</loc>\n    <lastmod>{latest}</lastmod>\n"
        f"    <changefreq>daily</changefreq>\n    <priority>1.0</priority>\n  </url>"
    ]
    for ed in sorted(editions, key=lambda x: x["date"], reverse=True):
        rows.append(
            f"  <url>\n    <loc>{xml_escape(site_base)}/{ed['date']}/</loc>\n"
            f"    <lastmod>{ed['date']}</lastmod>\n    <changefreq>monthly</changefreq>\n"
            f"    <priority>0.8</priority>\n  </url>"
        )
    rows.append(
        f"  <url>\n    <loc>{xml_escape(site_base)}/privacy.html</loc>\n"
        f"    <changefreq>yearly</changefreq>\n    <priority>0.2</priority>\n  </url>"
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(rows)
        + "\n</urlset>\n"
    )


def load_editions() -> list[dict]:
    editions = []
    for path in sorted(DATA_DIR.glob("*.json")):
        # 에디션 파일만 읽는다(날짜 형식). data/fallback_themes.json 같은 설정 파일과 data/trends/ 하위는 건너뜀.
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", path.stem):
            continue
        with path.open(encoding="utf-8") as fh:
            ed = json.load(fh)
        ed["_path"] = path
        editions.append(ed)
    if not editions:
        raise SystemExit("data/ 에 YYYY-MM-DD.json 에디션이 없습니다.")
    editions.sort(key=lambda x: x["date"])
    return editions


def main() -> int:
    ap = argparse.ArgumentParser(description="MBTI 이슈 브리핑 정적 빌더")
    ap.add_argument("--date", help="이 날짜의 에디션만 다시 빌드 (예: 2026-12-26)")
    ap.add_argument("--allow-missing-audio", action="store_true", help="오디오 파일 확인을 건너뜀")
    args = ap.parse_args()

    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    editions = load_editions()

    # 전체 검증 (빌드 전에 모두 확인해 fail-safe)
    all_errs: list[str] = []
    for ed in editions:
        all_errs.extend(validate(ed, ed["_path"], args.allow_missing_audio))
    if all_errs:
        print("검증 실패 — 빌드를 중단합니다:", file=sys.stderr)
        for err in all_errs:
            print("  -", err, file=sys.stderr)
        return 1

    targets = editions
    if args.date:
        if not any(ed["date"] == args.date for ed in editions):
            print(f"data/{args.date}.json 이 없습니다.", file=sys.stderr)
            return 1
        targets = [ed for ed in editions if ed["date"] == args.date]

    # 오늘의 T/F 2택 OG 이미지(1200×630) — 날짜 페이지 og:image 로 연결된다. 실패하면 고정 og-image.png 로 대체.
    og_dates: set[str] = set()
    try:
        from make_og import render_og
    except Exception as exc:  # noqa: BLE001
        print(f"경고: make_og 를 불러오지 못해 OG 이미지 생성을 건너뜁니다 — {exc}", file=sys.stderr)
        render_og = None  # type: ignore[assignment]
    if render_og is not None:
        for ed in targets:
            try:
                render_og(ed)
                og_dates.add(ed["date"])
            except Exception as exc:  # noqa: BLE001
                print(f"경고: {ed['date']} OG 이미지 생성 실패 — {exc}", file=sys.stderr)
    for ed in editions:
        if (ROOT / "og" / f"{ed['date']}.png").is_file():
            og_dates.add(ed["date"])

    built: list[Path] = []
    for ed in targets:
        out_dir = ROOT / ed["date"]
        out_dir.mkdir(exist_ok=True)
        out_file = out_dir / "index.html"
        out_file.write_text(
            render_page(ed, template, is_root=False, og_daily=ed["date"] in og_dates), encoding="utf-8"
        )
        built.append(out_file)
        og_file = ROOT / "og" / f"{ed['date']}.png"
        if og_file.is_file():
            built.append(og_file)

    latest = editions[-1]
    (ROOT / "index.html").write_text(
        render_page(latest, template, is_root=True, og_daily=latest["date"] in og_dates), encoding="utf-8"
    )
    built.append(ROOT / "index.html")

    (ROOT / "sitemap.xml").write_text(render_sitemap(editions), encoding="utf-8")
    built.append(ROOT / "sitemap.xml")

    print(f"빌드 완료 · 에디션 {len(editions)}개 · 최신 {latest['date']}")
    for p in built:
        print("  -", p.relative_to(ROOT), f"({p.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
