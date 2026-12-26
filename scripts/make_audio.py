#!/usr/bin/env python3
"""MBTI 이슈 브리핑 — 공용 오디오 생성 (edge-tts, ko-KR-SunHiNeural)

하루치 data/YYYY-MM-DD.json 에서
  · 날짜 폴더 오디오: 인트로 1 + 기사 6(화면 카드 순서) + 아웃트로 1 = 8개 MP3
    → audio/YYYY-MM-DD/*.mp3  (읽어 주기 버튼이 인트로 + 보이는 카드 순서로 재생)
  · 고정 주소 합본: audio/today.mp3
    → 인트로("AI가 요약한 내용입니다") → 기사 6 → 아웃트로를 이어 붙인 하루치 한 파일.
      매일 아침 같은 주소(https://<사이트>/audio/today.mp3)를 덮어씁니다.

원자적 교체: 합본은 먼저 임시 파일(audio/.today.mp3.tmp)에 만들고, 성공했을 때만
os.replace 로 audio/today.mp3 를 바꿔치기합니다. 생성이 실패한 날에는 어제의
today.mp3 가 그대로 남아 재생됩니다.

16유형 × 6개 세트를 만들지 않고 하나의 공용 세트만 만듭니다.
읽는 내용은 우리가 쓴 짧은 제목·요약뿐이며(본문 복사 없음), 인트로에
"AI가 요약한 내용입니다"를 말로 알립니다. 유형별 한 줄(lens)은 읽지 않습니다.

사용법:
  python3 scripts/make_audio.py --date 2026-12-26
  python3 scripts/make_audio.py --date 2026-12-26 --force   # 기존 파일도 다시 생성
"""
from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import edge_tts

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
VOICE = "ko-KR-SunHiNeural"
WEEKDAYS = ["월", "화", "수", "목", "금", "토", "일"]
CAT_SAY = {
    "light": "가벼운 소셜 생활",
    "culture": "가벼운 문화 콘텐츠",
    "eco": "생활경제",
    "soc": "사회",
    "pol": "정치",
    "flex": "연말 공감",
    "life": "생활 트렌드",
}
SEQ = ["첫 번째", "두 번째", "세 번째", "네 번째", "다섯 번째", "여섯 번째", "일곱 번째", "여덟 번째"]

# TTS가 어색하게 읽는 표기만 최소한으로 바꾼다 (제목·요약 원문은 JSON에 그대로 둠)
PHRASES = [
    ("두쫀쿠→버터떡→머랭롤", "두쫀쿠에서 버터떡, 머랭롤"),
    ("→", "에서 "),
    ("전현무계획5", "전현무계획 시즌5"),
    ("예약등급(Q)을", "예약 등급 큐를"),
    ("Q등급", "큐 등급"),
    ("(Q)", " 큐 "),
    ("CU", "씨유"),
    ("LA", "엘에이"),
    ("SNS", "에스엔에스"),
    ("주 2~3회", "주 두세 번"),
    ("벙커C유", "벙커 씨유"),
    ("KISA", "한국인터넷진흥원"),
    ("t급", " 톤급"),
    ("~", "에서 "),
]

DAILY_AUDIO = ROOT / "audio" / "today.mp3"


def speech(text: str) -> str:
    for a, b in PHRASES:
        text = text.replace(a, b)
    text = text.replace("%", "퍼센트")
    text = text.replace("·", ", ")
    text = text.replace("(", " ").replace(")", " ")
    text = text.replace("…", ", ")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def build_segments(edition: dict) -> list[tuple[str, str]]:
    """날짜 폴더에 만들 MP3 순서: 인트로 → 기사 6(카드 순서) → 아웃트로."""
    date = dt.date.fromisoformat(edition["date"])
    weekday = WEEKDAYS[date.weekday()]
    intro = (
        f"MBTI 이슈 브리핑, {date.month}월 {date.day}일 {weekday}요일 아침입니다. "
        "오늘은 가벼운 소식부터 차례로 정리했어요. AI가 요약한 내용입니다. "
        "첫 번째 소식부터 들려드릴게요."
    )
    segs: list[tuple[str, str]] = [(edition["audio"]["intro"], speech(intro))]

    for idx, it in enumerate(edition["items"]):
        cat = it["category"]
        say = CAT_SAY.get(cat, "")
        lead = f"{SEQ[idx] if idx < len(SEQ) else str(idx + 1) + '번째'}, {say} 소식입니다." if say else f"{SEQ[idx] if idx < len(SEQ) else str(idx + 1) + '번째'} 소식입니다."
        body = f"{lead} {it['title']}. {it['summary']}"
        segs.append((it["audio"], speech(body)))

    outro_name = (edition["audio"].get("outro") or "outro.mp3")
    outro = (
        "오늘의 MBTI 이슈 브리핑은 여기까지입니다. 화면 아래 오늘의 두 택 투표도 한번 골라 보세요. "
        "내일 아침에 또 만나요."
    )
    segs.append((outro_name, speech(outro)))
    return segs


async def generate(edition: dict, force: bool) -> None:
    out_dir = ROOT / edition["audio"]["dir"]
    out_dir.mkdir(parents=True, exist_ok=True)
    segments = build_segments(edition)
    total = 0
    for filename, text in segments:
        path = out_dir / filename
        if path.exists() and not force:
            size = path.stat().st_size
            total += size
            print(f"skip  {path.relative_to(ROOT)} ({size:,} bytes, 이미 있음)")
            continue
        communicate = edge_tts.Communicate(text, VOICE)
        await communicate.save(str(path))
        size = path.stat().st_size
        total += size
        print(f"saved {path.relative_to(ROOT)} ({size:,} bytes) · {len(text)}자")
    print(f"완료 · 날짜 오디오 {len(segments)}개 · 합계 {total:,} bytes ({total / 1024:.0f} KB)")

    # ── 고정 주소 합본 audio/today.mp3 ──────────────────────────────
    # 인트로 → 기사 6 → 아웃트로 순서 그대로. 임시 파일에 만든 뒤 성공했을 때만 교체한다.
    parts = [out_dir / name for name, _ in segments]
    missing = [p for p in parts if not p.is_file() or p.stat().st_size == 0]
    if missing:
        raise SystemExit(f"합본에 넣을 오디오가 없습니다: {[str(p) for p in missing]}")

    DAILY_AUDIO.parent.mkdir(parents=True, exist_ok=True)
    tmp_out = DAILY_AUDIO.parent / ".today.tmp.mp3"
    if tmp_out.exists():
        tmp_out.unlink()

    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        with tempfile.TemporaryDirectory() as td:
            list_file = Path(td) / "list.txt"
            list_file.write_text(
                "\n".join("file '" + p.resolve().as_posix().replace("'", "'\\''") + "'" for p in parts) + "\n",
                encoding="utf-8",
            )
            cmd = [
                ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                "-f", "concat", "-safe", "0", "-i", str(list_file),
                "-c:a", "libmp3lame", "-b:a", "64k", "-f", "mp3", tmp_out.as_posix(),
            ]
            res = subprocess.run(cmd, capture_output=True, text=True)
            if res.returncode != 0:
                if tmp_out.exists():
                    tmp_out.unlink()
                raise SystemExit(f"ffmpeg 합본 실패: {res.stderr.strip()[:400]}")
        method = "ffmpeg concat"
    else:
        # ffmpeg가 없는 환경: 합본 스크립트를 edge-tts로 직접 읽어 한 파일로 만든다.
        full_text = " ".join(t for _, t in segments)
        communicate = edge_tts.Communicate(full_text, VOICE)
        await communicate.save(str(tmp_out))
        method = "edge-tts combined script"

    size = tmp_out.stat().st_size if tmp_out.exists() else 0
    if size < 10_000:
        if tmp_out.exists():
            tmp_out.unlink()
        raise SystemExit(f"합본 오디오가 비정상적으로 작습니다 ({size} bytes) — audio/today.mp3 교체를 취소합니다")
    os.replace(tmp_out, DAILY_AUDIO)  # 원자적 교체: 실패한 날엔 어제 파일이 그대로 남는다
    print(f"saved audio/today.mp3 ({size:,} bytes) · {len(parts)}개 트랙 · {method} · 원자적 교체 완료")


def main() -> int:
    ap = argparse.ArgumentParser(description="MBTI 이슈 브리핑 공용 오디오(인트로+기사 6+아웃트로) + audio/today.mp3 생성")
    ap.add_argument("--date", required=True, help="에디션 날짜 YYYY-MM-DD")
    ap.add_argument("--force", action="store_true", help="이미 있는 MP3도 다시 생성")
    args = ap.parse_args()

    path = DATA_DIR / f"{args.date}.json"
    if not path.is_file():
        print(f"data/{args.date}.json 이 없습니다.", file=sys.stderr)
        return 1
    edition = json.loads(path.read_text(encoding="utf-8"))
    asyncio.run(generate(edition, args.force))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
