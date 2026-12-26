#!/usr/bin/env python3
"""MBTI 이슈 브리핑 — 오늘의 T/F 2택 질문 공유 카드(OG 이미지, 1200×630) 생성기

data/YYYY-MM-DD.json 의 날짜·daily_poll(질문, T/F 보기)만으로 og/YYYY-MM-DD.png 를 만든다.
기사 사진·로고(저작권) 없이 글자와 도형만 그린다.

사용법:
  python3 scripts/make_og.py --date 2026-12-26   # og/2026-12-26.png
  python3 scripts/make_og.py --all               # data/ 에 있는 모든 에디션

generate.py 가 빌드 때 자동으로 호출하며, 날짜 페이지의 og:image / twitter:image 로 연결된다.
한글 폰트(Noto Sans CJK KR 등)가 없으면 조용히 실패하지 않고 오류를 내고,
generate.py 는 이 경우 고정 og-image.png 로 대체한다.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
except Exception as exc:  # noqa: BLE001
    raise SystemExit(f"Pillow 가 필요합니다: {exc}")

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
OG_DIR = ROOT / "og"
W, H = 1200, 630
WEEKDAYS = ["월", "화", "수", "목", "금", "토", "일"]

FONT_CANDIDATES = [
    "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansKR-Regular.otf",
    "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
    "/System/Library/Fonts/AppleSDGothicNeo.ttc",
    "C:/Windows/Fonts/malgun.ttf",
    "C:/Windows/Fonts/arial.ttf",
]

# 팔레트 (site CSS 의 T 파랑 · F 핑크와 같은 계열)
BG_FROM = (44, 95, 233)
BG_TO = (9, 18, 52)
INK_DARK = (14, 21, 54)
WHITE = (255, 255, 255)
MUTED = (205, 213, 238)
T_BG, T_INK, T_BADGE = (232, 240, 255), (18, 48, 122), (31, 79, 216)
F_BG, F_INK, F_BADGE = (255, 232, 240), (122, 18, 56), (194, 37, 92)


def find_font() -> str:
    for p in FONT_CANDIDATES:
        if Path(p).is_file():
            return p
    for cmd in (["fc-match", "-f", "%{file}", "Noto Sans CJK KR:lang=ko"],
                ["fc-match", "-f", "%{file}", "sans:lang=ko"]):
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=5).stdout.strip()
            if out and Path(out).is_file():
                return out
        except Exception:  # noqa: BLE001
            pass
    for pattern in ("NotoSansCJK*", "NotoSansKR*", "NanumGothic*", "malgun*"):
        for base in ("/usr/share/fonts", "/usr/local/share/fonts"):
            hits = sorted(Path(base).rglob(pattern)) if Path(base).is_dir() else []
            if hits:
                return str(hits[0])
    raise RuntimeError("한글 폰트를 찾지 못했습니다 (Noto Sans CJK KR 등 설치 필요)")


def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size)


def text_w(fnt: ImageFont.FreeTypeFont, text: str) -> float:
    try:
        return fnt.getlength(text)
    except Exception:  # noqa: BLE001
        return fnt.getbbox(text)[2]


def wrap(fnt: ImageFont.FreeTypeFont, text: str, max_w: float) -> list[str]:
    """공백 우선 줄바꿈(한국어 keep-all). 한 토막이 폭을 넘으면 글자 단위로 나눈다."""
    lines: list[str] = []
    cur = ""
    for token in str(text).split():
        trial = token if not cur else f"{cur} {token}"
        if text_w(fnt, trial) <= max_w:
            cur = trial
            continue
        if cur:
            lines.append(cur)
        cur = ""
        if text_w(fnt, token) <= max_w:
            cur = token
        else:
            for ch in token:
                if text_w(fnt, cur + ch) <= max_w:
                    cur += ch
                else:
                    lines.append(cur)
                    cur = ch
    if cur:
        lines.append(cur)
    # 외톨이 글자 방지: 줄 끝에 한 글자 토막(예: "줄")만 남으면 다음 줄로 넘긴다.
    for i in range(len(lines) - 1):
        toks = lines[i].split()
        if toks and len(toks[-1]) == 1:
            cand = toks[-1] + " " + lines[i + 1]
            if text_w(fnt, cand) <= max_w:
                lines[i] = " ".join(toks[:-1])
                lines[i + 1] = cand
    return lines


def wrap_sentences(fnt: ImageFont.FreeTypeFont, text: str, max_w: float) -> list[str]:
    """문장 단위로 먼저 나눠 한국어 줄바꿈이 어색하게 끊기지 않게 한다."""
    lines: list[str] = []
    for sent in re.split(r"(?<=[.?!])\s+", str(text).strip()):
        if sent:
            lines.extend(wrap(fnt, sent, max_w))
    return lines


def draw_text(d: ImageDraw.ImageDraw, xy, text: str, fnt: ImageFont.FreeTypeFont, fill, bold: int = 0) -> None:
    # 굵게: 폰트에 Bold 파일이 없으므로 같은 색 stroke 로 살짝 굵게 그린다.
    if bold:
        d.text(xy, text, font=fnt, fill=fill, stroke_width=bold, stroke_fill=fill)
    else:
        d.text(xy, text, font=fnt, fill=fill)


def center_text_y(fnt: ImageFont.FreeTypeFont, top: float, box_h: float) -> float:
    bbox = fnt.getbbox("가")
    th = bbox[3] - bbox[1]
    return top + (box_h - th) / 2 - bbox[1]


def background() -> Image.Image:
    img = Image.new("RGB", (W, H))
    px = img.load()
    for y in range(H):
        ty = y / H
        for x in range(W):
            t = 0.55 * (x / W) + 0.45 * ty
            px[x, y] = (
                int(BG_FROM[0] + (BG_TO[0] - BG_FROM[0]) * t),
                int(BG_FROM[1] + (BG_TO[1] - BG_FROM[1]) * t),
                int(BG_FROM[2] + (BG_TO[2] - BG_FROM[2]) * t),
            )
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((820, -200, 1420, 380), fill=(120, 170, 255, 66))
    gd.ellipse((-180, 360, 380, 820), fill=(255, 120, 170, 42))
    glow = glow.filter(ImageFilter.GaussianBlur(90))
    return Image.alpha_composite(img.convert("RGBA"), glow).convert("RGB")


def pill(d: ImageDraw.ImageDraw, x: float, y: float, h: float, text: str, fnt, fg, *, bg=None,
         border=None, pad: int = 22, bold: int = 1) -> float:
    w = text_w(fnt, text) + pad * 2
    r = h / 2
    if bg is not None:
        d.rounded_rectangle((x, y, x + w, y + h), radius=r, fill=bg)
    if border is not None:
        d.rounded_rectangle((x, y, x + w, y + h), radius=r, outline=border[0], width=border[1])
    draw_text(d, (x + pad, center_text_y(fnt, y, h)), text, fnt, fg, bold)
    return w


def date_label_ko(date_str: str) -> str:
    d = dt.date.fromisoformat(date_str)
    return f"{d.year}년 {d.month}월 {d.day}일 ({WEEKDAYS[d.weekday()]})"


def render_og(edition: dict, out_path: Path | None = None) -> Path:
    """에디션 하나의 오늘의 T/F 2택 카드(1200×630)를 그려 og/YYYY-MM-DD.png 로 저장."""
    date = edition["date"]
    poll = edition.get("daily_poll") or {}
    axis = poll.get("axis", "T/F")
    prompt = str(poll.get("prompt", "")).strip()
    opts = {o.get("key"): str(o.get("label", "")).strip() for o in (poll.get("options") or [])}
    k1, k2 = ("J", "P") if axis == "J/P" else ("T", "F")
    opt1 = opts.get(k1, "")
    opt2 = opts.get(k2, "")
    if not prompt:
        raise ValueError(f"{date}: daily_poll.prompt 가 없어 OG 카드를 만들 수 없습니다")

    fpath = find_font()
    img = background()
    d = ImageDraw.Draw(img)
    pad = 56

    # ── 상단: 날짜 알약 + 오늘의 2택 알약 + 브랜드 ──
    date_str = date_label_ko(date)
    f_date = font(fpath, 29)
    pill(d, pad, 40, 56, date_str, f_date, INK_DARK, bg=WHITE, bold=1)

    f_axis = font(fpath, 26)
    axis_text = f"오늘의 {axis} 2택"
    w_date = text_w(f_date, date_str) + 44
    pill(d, pad + w_date + 12, 40, 56, axis_text, f_axis, WHITE, border=((200, 216, 255), 2), bold=1)

    f_brand = font(fpath, 29)
    brand = "MBTI 이슈 브리핑"
    bw = text_w(f_brand, brand)
    bx = W - pad - bw
    draw_text(d, (bx, center_text_y(f_brand, 40, 56)), brand, f_brand, WHITE, 1)
    for i, c in enumerate(((255, 212, 59), (76, 141, 255), (167, 139, 250))):
        cx = bx - 30 - (2 - i) * 17
        cy = 68
        d.ellipse((cx - 7, cy - 7, cx + 7, cy + 7), fill=c)

    # ── 질문(오늘의 T/F 2택 headline) ──
    q_size = 46
    max_q_w = W - pad * 2
    while q_size >= 34:
        f_q = font(fpath, q_size)
        q_lines = wrap_sentences(f_q, prompt, max_q_w)
        if len(q_lines) <= 3:
            break
        q_size -= 4
    lh = int(q_size * 1.28)

    # 질문 + 보기 카드를 상단 알약(96)과 하단 한 줄(572) 사이에 세로 가운데로 놓는다.
    gap = 24
    col_w = (W - pad * 2 - gap) / 2
    box_h = 150
    content_h = len(q_lines) * lh + 34 + box_h
    q_top = 150 + max(0, (400 - content_h) // 2)
    y = q_top
    for line in q_lines:
        draw_text(d, (pad, y), line, f_q, WHITE, 2 if q_size >= 42 else 1)
        y += lh
    q_bottom = y

    # ── T(파랑) · F(핑크) 보기 카드 2장 ──
    box_top = q_bottom + 34
    boxes = (
        (pad, k1, opt1, T_BG, T_INK, T_BADGE),
        (pad + col_w + gap, k2, opt2, F_BG, F_INK, F_BADGE),
    )
    f_badge = font(fpath, 38)
    for x0, key, label, bg, ink, badge in boxes:
        d.rounded_rectangle((x0, box_top, x0 + col_w, box_top + box_h), radius=26, fill=bg)
        d.rounded_rectangle((x0 + 2, box_top + 2, x0 + col_w - 2, box_top + box_h - 2),
                            radius=24, outline=badge, width=3)
        cx, cy = x0 + 26 + 34, box_top + box_h / 2
        d.ellipse((cx - 34, cy - 34, cx + 34, cy + 34), fill=badge)
        bbox = f_badge.getbbox(key)
        draw_text(d, (cx - (bbox[2] + bbox[0]) / 2, cy - (bbox[3] + bbox[1]) / 2), key, f_badge, WHITE, 1)
        # 보기 라벨: 카드 안에서 세로 가운데, 2줄 안팎
        tx = x0 + 26 + 68 + 20
        tw = col_w - (tx - x0) - 22
        size = 27
        while size >= 20:
            f_opt = font(fpath, size)
            lines = wrap(f_opt, label, tw)
            if len(lines) <= 3:
                break
            size -= 2
        olh = int(size * 1.32)
        ty = box_top + (box_h - len(lines) * olh) / 2
        for line in lines:
            draw_text(d, (tx, ty), line, f_opt, ink, 1 if size >= 24 else 0)
            ty += olh

    # ── 하단 한 줄 ──
    f_foot = font(fpath, 25)
    foot_y = 572
    draw_text(d, (pad, foot_y), f"골라 보면 {k1} · {k2} 두 쪽 해설이 열려요", f_foot, WHITE, 1)
    f_note = font(fpath, 17)
    note = "AI가 요약한 내용입니다"
    draw_text(d, (W - pad - text_w(f_note, note), foot_y + 7), note, f_note, MUTED, 0)

    out = Path(out_path) if out_path else (OG_DIR / f"{date}.png")
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".png.tmp")
    img.save(tmp, format="PNG", optimize=True)
    tmp.replace(out)
    return out


def load_edition(date: str) -> dict:
    path = DATA_DIR / f"{date}.json"
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def main() -> int:
    ap = argparse.ArgumentParser(description="오늘의 T/F 2택 OG 이미지(1200×630) 생성기")
    ap.add_argument("--date", help="이 날짜의 에디션만 (예: 2026-12-26)")
    ap.add_argument("--all", action="store_true", help="data/ 의 모든 YYYY-MM-DD.json")
    args = ap.parse_args()

    if args.all:
        dates = sorted(p.stem for p in DATA_DIR.glob("*.json") if len(p.stem) == 10 and p.stem[4] == "-")
    elif args.date:
        dates = [args.date]
    else:
        ap.print_help()
        return 1
    for date in dates:
        out = render_og(load_edition(date))
        print(f"OG 생성 · {out.relative_to(ROOT)} ({out.stat().st_size:,} bytes, {W}×{H})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
