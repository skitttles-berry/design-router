# 0025 README에는 처음 쓰는 사람에게 필요한 내용만 두고 대표 이미지를 더한다

## 맥락

README(약 18KB)에는 설치자에게 필요한 정보와 작성자, 개발자용 정보(작성자 모드, 지킬 규칙, 문서 표, 데이터 폴더 내부 동작)가 섞여 있었고 이미지가 없었다. 사용자는 README를 처음 쓰는 사람을 기준으로 문장과 구성 모두 새로 쓰고, 최상단에 이 프로젝트에 어울리는 대표 이미지를 두기로 했다. 형식은 다음 레퍼런스 조사(2026-12-14)에서 이 프로젝트에 맞는 것을 골랐다.

| 출처 | 확인한 내용 |
|---|---|
| GitHub Blog "How to make your images in Markdown on GitHub adjust for dark mode and light mode"(2025-04-18, https://blog.github.com/developer-skills/github/how-to-make-your-images-in-markdown-on-github-adjust-for-dark-mode-and-light-mode/), GitHub Docs "Quickstart for writing on GitHub"(https://docs.github.com/en/enterprise-server@3.20/get-started/writing-on-github/getting-started-with-writing-and-formatting-on-github/quickstart-for-writing-on-github) | `<picture>` 요소와 `prefers-color-scheme`로 밝은 화면, 어두운 화면에 다른 이미지를 보여 준다. `<img>`가 기본(대체) 이미지다. |
| gitdebt "Light and dark mode images in a GitHub README"(2026-10-30, https://gitdebt.com/guides/readme-dark-mode-images) | 두 이미지는 가로세로 크기를 같게 해 화면 설정이 바뀌어도 페이지가 움직이지 않게 한다. 대체 텍스트는 `<img>`에 한 번 적는다. |
| joshidikshant/github-growth-kit `RESEARCH-CORPUS.md`(https://github.com/joshidikshant/github-growth-kit/blob/main/RESEARCH-CORPUS.md, 2026-07-07, 빠르게 성장한 저장소 17곳의 README 첫 화면 측정) | 굵은 한 줄 소개 17/17, 로고나 배너 14/17(밝은/어두운 `<picture>`가 가장 많음), 배지 묶음 15/17(중앙값 5~6개), 화면이나 영상 10/17, 첫 화면의 GIF 0/17, 바로가기 줄 7/17, 비교 절 9/17, 길이 중앙값 452줄과 H2 14개. 설명 공식 예: "Orca is the ADE for working with a fleet of parallel agents" 같은 범주 명명, rtk 같은 수치형. |
| kerryhatcher/banger-readme `docs/emerging-patterns.md`(https://github.com/kerryhatcher/banger-readme/blob/main/docs/emerging-patterns.md) | 접을 수 있는 `<details>` 블록으로 길이와 깊이를 함께 해결, GitHub가 직접 그리는 Mermaid 다이어그램, "[무엇] for [누구] that [이점]" 형식의 한 줄 설명. |
| livlign/claude-skills `repo-visuals/craft/reference-gallery.md`(https://github.com/livlign/claude-skills/blob/main/plugins/repo-visuals/skills/repo-visuals/craft/reference-gallery.md) | 상단 이미지 유형 다섯 가지(터미널 실행 GIF, 제품 화면, 로고 중심, 분위기 배너, 구조도). 화면이 없는 설정, 구조 중심 저장소는 대표 산출물이나 구조도를 상단에 둔다. 밝은/어두운 대응 이미지는 제품처럼 보이고 싶은 저장소의 신호다. |
| matiassingers/awesome-readme(https://github.com/matiassingers/awesome-readme) | 좋은 README의 공통 요소: 로고, 명확한 설명, 화면, 단계별 설치, 목차, 더 읽을 링크. |
| 비슷한 저장소의 README(각 저장소의 GitHub 첫 화면, 등록 저장소는 `repo/` 아래 clone의 README) | `pbakaus/impeccable`: 적용 전후 비교 이미지 표. `Leonxlnx/taste-skill`: 밝은/어두운 워드마크 `<picture>`와 정적 배지. `nextlevelbuilder/ui-ux-pro-max-skill`: 배지 묶음과 웹사이트 화면. `rtk-ai/rtk`: `.github/assets/`의 배너, 굵은 한 줄 소개, 배지, 바로가기 줄. `astral-sh/uv`: 배지, 밝은/어두운 성능 그림, Highlights 목록. `obra/superpowers`: 목차와 동작 설명 서술. `JuliusBrussee/caveman`: 로고 배너와 바로가기 줄. |

## 결정

- README에는 처음 쓰는 사람에게 필요한 내용만 둔다: 소개, 빠른 시작, 설치, 사용 예시, 외부 동작과 신뢰 안내, 지원 환경, 등록된 저장소, 업데이트, 문제 해결, 제거, 앞부분의 영어 안내, 개발 문서 한 줄. 이미 설치한 사람이 업데이트, 제거, 문제 해결을 찾는 경우도 README가 맡는다. 외부 동작과 신뢰 안내는 보안 고지이므로 줄이지 않는다.
- 데이터 폴더, 시안 절차 같은 세부 동작은 플러그인 `docs/`와 스킬 문서에 두고 README에 다시 적지 않는다. 작성자 모드, 지킬 규칙, 문서 표, 내부 구조도는 README에서 지운다.
- 문장과 구성은 모두 새로 쓴다. 사실은 지금 README, 플러그인 `docs/`, 두 스킬 문서에 적힌 것만 쓰고, 등록 목록 전체의 수치는 쓰지 않는다(0006).
- 형식은 레퍼런스 조사에서 다음을 골랐다.
  - 첫 화면은 대표 이미지, 굵은 한 줄 소개(한국어, 수치 없음), 정적 배지, 주요 절 바로가기 줄 순서로 두고, 그다음 영어 안내를 둔다.
  - 배지는 shields.io 같은 정적 배지만 몇 개 쓴다. 별 수, 내려받기 수처럼 바뀌는 값의 배지와 라이선스 배지는 쓰지 않는다. 저장소에 LICENSE 파일이 없다.
  - 동작 흐름은 사용자 관점에서 Mermaid 다이어그램으로 그린다. 제작 요청은 시안 3개와 비교 페이지, 사용자 선택, 최종 디자인과 점검으로 이어지고, 검토, 점검, 조사, 작은 수정은 바로 실행한 뒤 점검한다.
  - 처음 쓰는 사람이 바로 따라 해야 하는 내용(빠른 시작, 설치 명령)은 펼쳐 두고, 길고 일부 사람에게만 필요한 내용은 `<details>`로 접을 수 있다.
  - 제목이 정확히 "설치"인 절을 둔다. `docs/operations.md`가 이 절을 가리키고, GitHub 설치 시험이 README의 설치 명령을 쓴다.
  - GIF, 영상, 다국어 README 파일(README 전체의 영어판 포함), 수치 배지, 후원이나 별 기록 차트는 쓰지 않는다.
- 대표 이미지는 라우터라는 성격을 그림으로 보여 주는 개념 배너(분위기 배너와 구조도의 중간)로 한다. 요청 하나가 여러 디자인 스킬을 거쳐 시안 A, B, C로 나뉘는 장면이다. 이미지 안의 글자는 `design-router`와 `A`, `B`, `C`뿐이고, 다른 회사나 프로젝트의 로고, 캐릭터, 문구, 워터마크를 넣지 않으며, 등록 목록의 수치를 그림으로 암시하지 않는다.
- 대표 이미지는 밝은 화면용과 어두운 화면용 두 장을 같은 가로세로 크기로 만들고, `<picture>`와 `prefers-color-scheme`로 바꿔 보여 준다. 밝은 화면용 `<img>`가 기본 이미지이며 대체 텍스트(한국어)를 한 번 적는다. 두 장은 후보 세 장 가운데 사용자가 고른 것을 바탕으로 만든다.
- 후보는 Codex 내장 이미지 생성 기능(모델 `gpt-6.3-astra`, 추론 수준 `high`)으로 만들었다. 사용자는 미색 종이에 남색과 주홍 두 색으로 찍은 인쇄물 느낌의 후보를 골랐다. 어두운 화면용은 같은 이미지의 잉크 색만 바꿔(종이는 짙은 남색, 남색 잉크는 크림색, 주홍 잉크는 주홍) 만들었으므로 두 장의 구도가 같다.
- README 이미지는 `.github/assets/`에 두고, 두 장 합쳐 약 200KB 이하로 줄인다. 설치하는 사람은 처음 준비와 배포 목록 갱신 때 저장소의 최신 파일 전체(이미지를 더하기 전 기준 약 290KiB, 2026-12-14 측정)를 받기 때문이다.

## 대안

- **내용을 유지하고 구성만 바꿈**: 사용자가 고르지 않았다. 사용자는 내용과 구성을 모두 새로 쓰기로 했다.
- **README에만 있던 정보를 README 안에 남김, 다른 문서로 옮김**: 사용자가 고르지 않았다. 사용자는 필요 없는 정보를 지우기로 했다.
- **이미지 장당 1MB까지 허용**: 사용자가 고르지 않았다. 설치하는 사람이 받는 양이 지금의 약 여덟 배가 된다.
- **제품 화면 목업, 로고 중심 이미지**: 사용자가 고르지 않았다.
- **이미지 한 장**: 사용자가 고르지 않았다.
- **고른 후보를 어두운 색감으로 다시 그린 변형 세 장**(차콜과 형광 분홍, 짙은 남색과 주홍, 검정과 코발트블루): 사용자는 원래 후보를 골랐다.

## 결과

- 코드를 바꿀 때 README에 세부 동작을 다시 적지 않는다. README의 범위와 이미지 규칙은 `docs/standards.md`의 "README"에 있다.
- README에서 지운 정보는 원래 있던 문서에서 찾는다. 데이터 폴더의 세부는 플러그인 `docs/contracts.md`, `docs/business-rules.md`, `docs/first-setup.md`, 시안 절차와 지시 문구는 라우터 스킬 문서와 `references/`, 작성자 모드와 직접 적은 항목의 마무리는 `docs/operations.md`, 내부 구조는 `docs/architecture.md`, 지킬 규칙은 `CLAUDE.md`, `docs/standards.md`, 플러그인 `docs/security.md`에 있다.
- 처음 준비와 배포 목록 갱신에서 저장소의 최신 파일 전체를 받는 문제는 고치지 않고 `docs/tracking/findings.md`에 남긴다.
