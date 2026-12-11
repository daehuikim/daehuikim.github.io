# daehuikim.github.io

Personal homepage of Daehui Kim (김대희). One data file builds the site and both CVs, and a daily GitHub Action keeps citations, stars and images fresh.

## 무엇을 고치면 무엇이 바뀌나

| 하고 싶은 것 | 고칠 곳 |
|---|---|
| 경력, 학력, 논문, 프로젝트, 수상, 소식 추가·수정 | `data/cv.yml` |
| 소개(About) 문단 | 프로필 README의 `<!-- about:start -->` ~ `<!-- about:end -->` 사이 (없으면 `cv.yml`의 `profile.about`) |
| 사진, 논문 그림, 기사 사진 | `assets/img/`에 파일을 넣고 `cv.yml`에서 `image:` 또는 `photo:`로 경로 지정 |
| 회사·학교·학회 로고 | `assets/logos/`에 파일을 넣고 `logo:`로 지정, 또는 `logo_domain: example.com`만 적으면 자동으로 받아옴 |
| 포트폴리오 PDF | `files/portfolio.pdf`를 새 파일로 교체 |
| 디자인 | `templates/index.html` (홈페이지), `templates/cv.html` (CV PDF) |

github.com에서 파일을 열고 연필 아이콘으로 고친 뒤 Commit 하면 2분쯤 뒤 사이트와 `cv-en.pdf`, `cv-ko.pdf`가 함께 갱신됩니다.

텍스트는 한 값이면 두 언어에 같이 쓰이고, `{ en: ..., ko: ... }`로 쓰면 언어별로 나뉩니다. 항목에 `cv: false`를 붙이면 사이트에만, `site: false`를 붙이면 CV에만 나옵니다.

## 자동으로 관리되는 것 (매일 03:00 KST)

- **Google Scholar**: 논문별 인용수와 총 인용수. `cv.yml`에 없는 새 논문이 Scholar에 생기면 사이트에 자동 추가됩니다.
- **GitHub**: `repos:`에 적은 저장소의 스타 수.
- **About**: 프로필 README의 표시된 구간.
- **이미지**: arXiv 링크가 있는데 `image:`가 없는 논문은 첫 번째 그림을 `assets/img/auto/`에 받아 둡니다. `logo_domain:`만 있는 항목은 로고를 `assets/logos/auto/`에 받아 둡니다. 받은 파일은 저장소에 커밋되므로 마음에 안 들면 직접 바꾸거나 `image:`를 지정하면 됩니다.

가져오기에 실패하면 전날 데이터를 그대로 씁니다. 빌드 로그의 `warning: ... file not found`는 `cv.yml`에 적은 이미지 경로가 틀렸다는 뜻입니다.

## 처음 한 번 설정

1. **Settings → Pages → Source**를 `GitHub Actions`로 바꿉니다.
2. `data/cv.yml`의 `links.scholar_id`에 Scholar 주소의 `user=` 뒤 값을, `links.linkedin`에 LinkedIn 주소를 넣습니다.
3. (권장) [SerpAPI](https://serpapi.com) 무료 키를 받아 **Settings → Secrets and variables → Actions**에 `SERPAPI_KEY`로 저장합니다. 없으면 `scholarly` 스크래핑으로 대신하는데, Google이 가끔 막습니다.
4. **Actions → Build and deploy site → Run workflow**로 첫 빌드를 돌립니다.

## 검색엔진 (SEO / GEO)

빌드할 때 자동으로 만들어지는 것:

- `index.html`(영어)과 `ko.html`(한국어)에 본문이 미리 렌더링되어 들어갑니다. JS를 실행하지 않는 크롤러(GPTBot, ClaudeBot, PerplexityBot 등)도 전체 내용을 읽습니다.
- title, description, canonical, hreflang, Open Graph, JSON-LD(ProfilePage + Person + 논문 목록). 이름은 Daehui Kim / 김대희 / daehuikim 세 가지로 묶입니다.
- `robots.txt`, `sitemap.xml`, `llms.txt`(AI 검색용 요약).

Search Console / 네이버 소유 확인: `cv.yml`의 `site.google_site_verification`, `site.naver_site_verification`에 "HTML 태그" 방식의 content 값을 넣고 커밋하면 됩니다. "HTML 파일" 방식을 고르면 받은 파일을 `static/`에 넣으세요. 사이트 루트로 복사됩니다.

## 로컬에서 미리 보기

```bash
pip install -r requirements.txt
python scripts/sync.py        # 선택: 최신 데이터 받아오기
python scripts/build.py       # _site/ 생성
npm install --no-save playwright && npx playwright install chromium
node scripts/pdf.mjs          # _site/cv-en.pdf, _site/cv-ko.pdf
node scripts/prerender.mjs    # 렌더링된 본문을 index.html, ko.html에 저장 (검색엔진용)
python -m http.server -d _site
```
