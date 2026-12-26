# MBTI 이슈 브리핑 — 정적 웹 (2026-12-26 샘플 · 안 A + 디자인 3+α 개선 안 B)

하루 6건의 이슈를 MBTI 유형 한 줄과 함께 보여 주는 정적 웹입니다. 공개 저장소
`iamdokee-hub/mbti-briefing`에 올라가 **GitHub Pages**로 배포됩니다.

- 라이브: https://iamdokee-hub.github.io/mbti-briefing/
- 날짜 아카이브: https://iamdokee-hub.github.io/mbti-briefing/2026-12-26/
- 고정 주소 하루 합본 오디오: https://iamdokee-hub.github.io/mbti-briefing/audio/today.mp3
- 개인정보처리방침: https://iamdokee-hub.github.io/mbti-briefing/privacy.html

## 구성 (안 A + 디자인 3+α · 안 B)

- 하루 6건 = **가벼운 소셜·생활 2 + 핵심 시사 2 + 유연 1~2** (가벼운 주제를 **맨 위**, 핵심 시사를 **가운데**, 유연 주제를 아래)
- 기본 노출 3장 = 가벼운 2 + 핵심 시사 1(생활경제) → `소식 3개 더 보기`로 나머지 3장(핵심 시사 2 + 유연 2). 6건을 모두 펼치면 버튼은 비활성 `오늘 소식은 여기까지예요 · 내일 아침에 새 소식이 와요` 안내로 바뀜
- **오늘의 2택 투표 1개**(서버 없음 · `localStorage`만 · 가짜 집계 퍼센트 없음) — T(파랑) / F(핑크) 색 분리 + **T·F 배지와 보기 문구**를 함께 둔 버튼
- **첫 화면 2줄 리드(`hero`)** — 1줄: 오늘의 한 줄 요약(검증된 카드에서만) · 2줄: 오늘의 T/F 질문 미리보기(→ `#poll`로 스크롤)
- **날짜별 OG 카드 `og/YYYY-MM-DD.png`** — `scripts/make_og.py`가 날짜·질문·T/F 보기를 1200×630으로 그림(사진·로고 없음). 루트 `/`는 고정 `og-image.png`, 날짜 페이지 `/YYYY-MM-DD/`는 `og/YYYY-MM-DD.png`
- 수집 경로: 구글 트렌드 한국 일간 RSS(`scripts/fetch_trends.py`, 무료) + 요일 테마 fallback(`data/fallback_themes.json`)
- 고정 주소 하루 합본 오디오 **`audio/today.mp3`** (매일 아침 원자적 교체)
- **외부 통계 도구는 연결하지 않음**(안 B): GoatCounter·Cloudflare Web Analytics·Plausible 등 스니펫 없음, `privacy.html`의 "통계 도구 미연결" 문구 그대로.

## 이 저장소에 있는 것

```
mbti-briefing/
├─ index.html                     루트(/) — 최신 에디션 (generate.py가 생성)
├─ 2026-12-26/index.html          날짜 아카이브 (/YYYY-MM-DD/) (generate.py가 생성)
├─ sitemap.xml                    루트 + 날짜 페이지 + privacy.html (generate.py가 생성)
├─ robots.txt                     크롤러 허용 + Sitemap 주소
├─ og-image.png                   1200×630 고정 공유 카드 (루트 `/`용, 한글 폰트 렌더 확인 완료)
├─ og/2026-12-26.png              1200×630 날짜별 공유 카드 — 오늘의 T/F 질문 (make_og.py가 생성)
├─ privacy.html                   개인정보처리방침
├─ .nojekyll                      GitHub Pages Jekyll 처리 건너뜀
├─ data/2026-12-26.json           검증된 실제 기사 6건 + 16유형 한 줄(lens) + daily_poll + hero(첫 화면 2줄 리드)
├─ data/fallback_themes.json      빈 날 대비 요일 테마 풀
├─ data/trends/2026-12-26.json    fetch_trends.py 실행 결과
├─ audio/
│  ├─ today.mp3                   ★ 고정 주소 하루 합본 (인트로 → 기사 6 → 아웃트로, 약 3분 15초 · 1.5MB)
│  └─ 2026-12-26/*.mp3            날짜 오디오 8개 (intro + 기사 6 + outro, 약 1.14MB)
├─ scripts/
│  ├─ template.html               페이지 템플릿 (CSS + JS + 오늘의 2택 투표 포함)
│  ├─ generate.py                 data/*.json → index.html, YYYY-MM-DD/index.html, sitemap.xml, og/*.png (검증 fail-safe)
│  ├─ make_og.py                  data/*.json → og/YYYY-MM-DD.png (1200×630, Pillow + 한글 폰트)
│  ├─ make_audio.py               data/*.json → audio/YYYY-MM-DD/*.mp3 (8개) + audio/today.mp3 (원자적 교체)
│  ├─ fetch_trends.py             구글 트렌드 KR 일간 RSS 후보 수집
│  └─ verify_mvp.py               헤드리스 Chrome 검증 스크립트 (174개 체크 + 스크린샷)
└─ .github/workflows/daily-briefing.yml   매일 KST 06:00 빌드 → GitHub Pages 배포
```

`data/` · `scripts/` · `README.md` · `.github/` 는 저장소에는 있지만 **Pages 배포 산출물(`_site/`)에는 넣지 않습니다.**
배포 산출물에는 `index.html`, `YYYY-MM-DD/index.html`, `audio/`, `og-image.png`, `og/YYYY-MM-DD.png`, `privacy.html`, `sitemap.xml`, `robots.txt`, `.nojekyll` 만 들어갑니다.

## 다시 빌드하기

```bash
python3 scripts/fetch_trends.py --date 2026-12-26               # (선택) 오늘의 트렌드 후보 수집 → data/trends/2026-12-26.json
python3 scripts/make_audio.py --date 2026-12-26 --force         # 날짜 오디오 8개 + audio/today.mp3 (edge-tts, ko-KR-SunHiNeural)
python3 scripts/generate.py                                     # index.html + 2026-12-26/index.html + sitemap.xml + og/2026-12-26.png
python3 scripts/make_og.py --date 2026-12-26                    # (단독) OG 카드만 다시 그리기 · --all 은 전체 날짜
python3 scripts/verify_mvp.py                                   # 헤드리스 Chrome 검증 (로컬 서버)
python3 live-check-v3/verify_v3.py local                        # v3 디자인 검증 (_site/ 하위 경로 미리보기)
python3 live-check-v4/verify_v4.py local                        # v4(12문항 · 소식 3개 더 보기) 검증
```

`generate.py`는 빌드 전에 아래를 검증하고, 하나라도 어기면 0이 아닌 코드로 멈춥니다(CI fail-safe).

- 기사 6건, 카드 순서 **가벼운 2(L) → 핵심 시사 2(C) → 유연 2(F)**
- 기본 노출(default)은 맨 앞 3장(가벼운 2 + 핵심 시사 1)
- 가벼운·유연 카드는 **출처 2곳 이상(교차 확인)** 필요
- **정치(`pol`) 기사에는 lens 금지**(16유형 공통 동일 내용), 그 밖의 카드는 16유형 lens 모두 필요
- url·related는 https, 제목·요약에 꺾쇠(`<`, `>`) 금지
- `daily_poll` 존재: axis `T/F` 또는 `J/P`, 옵션 정확히 2개(key 순서 일치), **문구에 퍼센트(%) 금지**
- `hero`(선택): 있으면 `line1`·`line2` 비어 있지 않고 90자 이하, 꺾쇠 금지. 없으면 핵심 시사(eco) 제목 + 질문으로 자동 생성
- 오디오 파일 존재: `audio/YYYY-MM-DD/intro.mp3`, 기사 6개, `outro.mp3`, `audio/today.mp3`
- 템플릿 토큰 `{{...}}` 잔여 없음

## 사이트 주소 (`siteBase`)

- `data/YYYY-MM-DD.json`의 `"siteBase"`는 `https://iamdokee-hub.github.io/mbti-briefing` 입니다.
- 이 값으로 canonical · `og:url` · `og:image` · `twitter:image` · `sitemap.xml` 이 만들어집니다.
- OG 이미지: 루트 `/`는 고정 `og-image.png`, 날짜 페이지 `/YYYY-MM-DD/`는 `og/YYYY-MM-DD.png` (없으면 `og-image.png` 로 자동 대체). 날짜 페이지의 `og:title`·`og:description`·`twitter:*` 도 그날의 T/F 질문·보기로 맞춥니다.
- 페이지 안의 오디오·개인정보처리방침 링크는 **상대 경로**라서 `/mbti-briefing/` 하위 경로에서 동작합니다:
  - 루트: `audio/2026-12-26/…`, `privacy.html`
  - 날짜 페이지: `../audio/2026-12-26/…`, `../privacy.html`, `../index.html`

## 배포 — GitHub Pages (`.github/workflows/daily-briefing.yml`)

- 트리거: 매일 UTC 21:00 (KST 06:00) 스케줄 · `workflow_dispatch` · `main` 브랜치 push
- 흐름: 오늘(KST) `data/YYYY-MM-DD.json` 확인 → `make_audio.py` → `audio/today.mp3` 검증(`test -s` + `ffprobe` 30초 이상) → `generate.py` → 오래된 오디오(14일) 정리 → `_site/` 구성 → 개인정보 검사 → `upload-pages-artifact` → `deploy-pages` → `.github/last-run.txt` 커밋(60일 스케줄 정지 방지)
- 오늘 날짜 오디오와 `audio/today.mp3`가 이미 있으면 오디오 생성 단계는 건너뜁니다(코드 push로 인한 배포용).
- 개인정보 검사: `_site/`에서 `신명식`, `수택동`, `교문동`, `문정동`, `010-`, `1974`, `6239-9183`, `62399183` 패턴이 있으면 실패. 이메일은 `iamdokee@gmail.com`(개인정보처리방침 문의 메일)만 허용.
- 실패하면 배포 단계가 실행되지 않아 **직전 성공 배포본**이 그대로 유지됩니다.
- Pages 설정: 저장소 Settings → Pages → Source = **GitHub Actions**.

## v3 디자인 개선 (2026-12-26 · 안 B)

사용자(두키)가 노션 수첩에서 고른 **안 B — 디자인 3+α 개선만 먼저 라이브 반영 · 외부 통계 도구 미연결**:

1. **날짜별 OG 카드** — `scripts/make_og.py` (Pillow, 한글 폰트 Noto Sans CJK KR) 가 1200×630 PNG를 그림. 날짜(`2026년 12월 26일 (토)`), 오늘의 T/F 질문, T(파랑)·F(핑크) 보기 카드, `MBTI 이슈 브리핑` 브랜드. 뉴스 사진·`<ht:picture>`·로고 없음. `generate.py` 가 빌드 때 자동 호출.
2. **T/F 2택 카드** — T 파랑 / F 핑크 배경·테두리·배지, 굵은 `T`·`F` 배지 + 보기 문구 + 오른쪽 선택 원(✓), 최소 높이 62px. 버튼 아래 보상 한 줄 `골라 보면 T · F 두 쪽 해설이 열려요`(투표하면 숨김). 개인정보 안내는 1줄 + `<details>자세히</details>`. `localStorage` 키 `mbti_mvp_vote_2026-12-26`, 가짜 퍼센트 없음.
3. **첫 화면 2줄 리드** — 날짜 헤더 바로 아래 `.lead`: 1줄 오늘의 한 줄 요약(`hero.line1`), 2줄 오늘의 T/F 질문 미리보기(`hero.line2`, `href="#poll"`). 390×844 첫 화면에 날짜·리드 전체·`읽어 주기` 버튼이 함께 보임.
4. **작은 개선** — `MBTI 고르기` 칩을 파랑 테두리·연한 파랑 배경(44px)으로 한 단계 강조(읽어 주기보다는 보조), 카드 `flex`로 `출처` 줄을 그리드 카드 맨 아래 고정, 모바일 본문 16px·줄높이 1.6, `--quiet`를 `#5F6473`으로 올려 흰 카드/아이보리 배경 모두 AA(≥4.5:1) 충족, 터치 버튼 ≥44px.

검증: `live-check-v3/verify_v3.py` (179개 체크) + 기존 `scripts/verify_mvp.py` (67/67).

## v4 기능 (2026-12-26 · 수첩 `① 안 A` + `⑤ 개르 실행`)

1. **`MBTI 고르기` 12문항(가볍게 보는 참고용)** — E/I·S/N·T/F·J/P 각 3문항, 축이 연달아 겹치지 않게 섞은 고정 순서. 12개 응답을 배열(`answers[i]`)에 저장하고 마지막에 축별 다수결(3:0 확실 / 2:1 비슷해요)로 집계한다. `1 / 12` 진행 표시 + 진행 막대 + `이전 문항` 버튼(1번 문항 비활성, 44px 이상). 문항별 고정 `flip` 으로 E/S/T/J 보기가 항상 첫 번째에 오지 않게 하고, `이전 문항` 왕복 시 보기 순서는 그대로다. 결과 화면에 유형·축별 기울기·2:1 반대쪽 성향 안내를 보여 주고, `가볍게 보는 참고용` 문구를 유지한다(‘정식 검사’·‘공식 MBTI 검사’ 표현 없음).
2. **`소식 3개 더 보기` 버튼 + 끝 안내** — 첫 화면 3건, 버튼 한 번으로 예비 3건까지 총 6건 공개(안 A: 하루 1회 총 6개). 펼친 뒤 버튼은 `disabled` + `오늘 소식은 여기까지예요 · 내일 아침에 새 소식이 와요` 안내로 바뀐다. 읽음 흐림·3회 스키마·cron 사본은 이번 범위에서 제외.

검증: `scripts/verify_mvp.py` (174/174) + `live-check-v4/verify_v4.py` (로컬/라이브). 스크린샷은 `live-check-v4/` 에 저장.

## 구현 메모

- **기존 키 유지**: `mbti_type`, `mbti_source`, `quiz_ei`, `quiz_sn`, `quiz_tf`, `quiz_jp`. 추가: `mbti_last_visit`, `mbti_install_tip_dismissed`, **`mbti_mvp_vote_2026-12-26`**, **`mbti_quiz_v2_result`**(12문항 결과 배열·축별 집계 JSON, version 2).
- **12문항 결과 저장**: `mbti_quiz_v2_result` 에 `{version:2, type, source:'quiz12', axes, answers, at}` 를 저장하고, 메인 카드가 읽는 `mbti_type`·`mbti_source` 도 함께 갱신한다. 4문항 시절 `mbti_source='quiz'` 값만 있고 새 키가 없으면 유형 고르기 시트에 `예전 4문항 결과가 저장돼 있어요 · 새 12문항으로 다시 골라 보세요` 안내를 띄운다. 서버 전송 없음 · 기기 내부 저장만.
- **소식 3개 더 보기**: `moreOpen` 한 방향. 펼치면 버튼 `disabled` + 끝 안내 문구. `본문·오디오·뉴스 카드·OG·privacy.html` 무변경.
- **오늘의 2택 투표** (`#poll`): 서버·집계 없음. 선택은 `localStorage`에만 저장, 퍼센트·득표수 같은 가짜 집계 숫자 없음. 새로고침해도 선택 유지.
- **읽어 주기**: 인트로 + 현재 보이는 카드 순서대로 공용 MP3(최대 7개) 재생. 재생 중 카드 강조 + `scrollIntoView`.
- **어제 기준 배너**: 루트 페이지에서 서울 날짜가 에디션 날짜와 다르면 `어제 기준 브리핑이에요 · 오늘 소식을 준비 중이에요` 표시.
- **홈 화면 추가 안내**: 첫 오디오를 끝까지 다 읽었을 때만 한 줄 띄움. 닫으면 `mbti_install_tip_dismissed=1`.
- **이벤트 훅(쿠키 없음, 로컬 no-op)**: `track(name, detail)`가 `window.__mbtiEvents` 배열과 `mbti:event` CustomEvent에 남김. 방문 통계 도구는 아직 연결하지 않음.
- **공유**: Web Share API → 클립보드 복사 순서, 토스트로 결과 알림.
- **출처 표기**: 모든 카드 링크 앞에 `출처` 라벨, 카드마다 원문 + 관련 보도 2곳 이상 링크.

## 고정 주소 하루 합본 오디오 — `audio/today.mp3`

- **고정 URL**: https://iamdokee-hub.github.io/mbti-briefing/audio/today.mp3
- 2026-12-26 기준: MP3 24kHz 모노 64kbps · **195.3초(3분 15초)** · **1,563,116 bytes**
- 만드는 법: `scripts/make_audio.py`가 날짜 오디오 8개를 만든 뒤 ffmpeg concat으로 한 파일로 이어 붙임. 먼저 `audio/.today.tmp.mp3`에 만들고 크기 검사(≥10KB)를 통과했을 때만 `os.replace()`로 교체.
- 워크플로: `make_audio.py --force` 다음 단계에서 `test -s audio/today.mp3` + `ffprobe` 길이(30초 이상) 확인. 실패하면 배포 단계로 넘어가지 않음.
- 오래된 날짜 오디오 정리(`find audio -mindepth 2 … -mtime +14 -delete`)에서 `audio/today.mp3`(depth 1)는 빠져 매일 덮어씀.

### 아이폰 단축어 자동화 아이디어 (2단계)

1. 아이폰 **단축어 → 자동화 → 자동화 생성** — **알람이 중지될 때** 또는 **매일 아침**(예: 오전 7:00), "즉시 실행" 선택
2. 동작 두 개: **URL의 내용 가져오기** → `https://iamdokee-hub.github.io/mbti-briefing/audio/today.mp3`, **사운드 재생**(또는 **오디오 재생**) → 앞 동작의 출력

## 수집 경로 — 구글 트렌드 KR RSS + 요일 테마 fallback

- **직접 크롤링 없음**: 인스타그램·페이스북 로그인 벽 크롤링, X 유료 API는 MVP에서 제외.
- **`scripts/fetch_trends.py`**: `https://trends.google.com/trending/rss?geo=KR`을 stdlib `urllib` + `xml.etree.ElementTree`로 읽어 후보 키워드·관련 보도 링크를 `data/trends/YYYY-MM-DD.json`에 저장. `<ht:picture>` 이미지 주소는 읽지도 저장하지도 않음.
- **채택 규칙**: 기사화된 소셜 화제만, 출처 2곳 이상 교차 확인된 것만. 자체 요약 2문장 + 원문 출처 링크. 일반인 실명·계정·캡처·사진, 미성년자, 사건·사고 피해자 밈, 정치인·집단 조롱, 루머, 비협찬 광고 제외. **특정 MBTI 유형 비하 금지.**

## 검증된 기사 6건 (2026-12-25/26 보도 · 2026-12-26 확인)

| 순서 | id | 배지 | 제목 | 출처(원문 + 교차 확인) |
|---|---|---|---|---|
| ① 첫 화면 | light1 | 가벼운 소셜 · 생활 | 두쫀쿠→버터떡→머랭롤…올해 SNS 홀린 디저트, 연말 주자는 '머랭롤' | 전자신문 · 머니투데이 · 미주중앙일보 |
| ② 첫 화면 | culture1 | 가벼운 문화 · 콘텐츠 | 곽튜브, 스쿼트 대결 패배에 '한우 600만 원'…'전현무계획5' 크리스마스 먹트립 | 엑스포츠뉴스 · 더팩트 · 조선일보 |
| ③ 첫 화면 | eco1 | 핵심 · 생활경제 | 서울 아파트값 4주 연속 하락…낙폭 0.11%, 3년 8개월 만에 최대 | 연합뉴스 · 매매수급지수 |
| ④ 더 보기 | soc1 | 핵심 · 사회 | 관세청 세관신고 사이트 해킹…86만 명 이름·여권번호 일부 유출 추정 | 연합뉴스 · 동아일보 |
| ⑤ 더 보기 | flex1 | 유연 · 연말 공감 | '파티는 집에서, 회식은 점심에'…고물가가 바꾼 송년회 풍경 | 헤럴드경제 · SBS · 서울신문 |
| ⑥ 더 보기 | life1 | 유연 · 생활 트렌드 | 통합 대한항공, 미주 7개 노선 최저 운임 신설…평균 29.3% 인하 | 연합뉴스 · 파이낸셜뉴스 · 광화문뉴스 |

- 서울 아파트 매매수급지수는 검증값 **100.8** 로 고정.
- 저작권: 제목·요약은 사실만 담아 새로 쓴 짧은 정리이고 본문·사진은 쓰지 않았습니다. 원문은 각 언론사 링크로 연결합니다.
- 오늘은 정치(`pol`) 카드를 싣지 않았습니다.

### 오늘의 2택 투표 (`daily_poll`)

- **배지**: 오늘의 T/F 2택 · **축**: T/F · **저장 키**: `mbti_mvp_vote_2026-12-26`
- **질문**: 친구가 'SNS에서 본 머랭롤 먹으려 새벽 6시 반부터 줄 섰다'고 보내 왔어요. 내 첫 반응은?
  - **T** — 얼마나 맛있길래? 가격·대기 시간부터 따져요
  - **F** — 고생했어! 무슨 맛이 제일 맛있었어?

## 남은 체크리스트 (운영)

1. **매일 데이터 투입** — `data/YYYY-MM-DD.json`(기사 6건 + `daily_poll`)이 그날 KST 날짜로 저장소에 들어와야 그날 배포가 진행됩니다. 없으면 워크플로가 실패하고 직전 배포본이 유지됩니다.
2. **문의 메일** — 개인정보처리방침 문의 메일은 `iamdokee@gmail.com` (사용자 공개 승인 완료).
3. **검색 등록** — Google Search Console · 네이버 서치어드바이저에 `https://iamdokee-hub.github.io/mbti-briefing/sitemap.xml` 제출.
4. **AI 기본법 대응 범위 확인** — 페이지 상단·푸터·인트로 음성에 "AI가 요약한 내용입니다" 표시.
5. **RSS·언론사 약관 확인** — 제목+짧은 요약+원문 링크만 사용 중.
6. **방문 통계** — 무쿠키 통계 도구는 아직 연결하지 않음. 연결하면 `privacy.html` ②와 `template.html`의 이벤트 훅을 갱신.
7. **광고(애드핏/애드센스) 정책** — `*.github.io` 하위 경로에는 광고 게재 제약이 있어 커스텀 도메인 연결과 함께 검토.
8. **Pages 저장소 설정** — Settings → Pages → Source = GitHub Actions.
