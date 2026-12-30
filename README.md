# 광고 공공입찰 데일리

서울·6개 광역시·세종의 옥외·방송·모바일 광고 입찰공고와 전국 기관의 광고대행 공고('전국')를 매일 모아 한 페이지로 보여 줍니다.
민간 입찰(누리장터)은 전국을 따로 모읍니다.

- 출처: 나라장터, 온비드, 누리장터(공공데이터포털 API), 서울·부산·대전교통공사 입찰 게시판
- 갱신: 매일 아침(한국시간 05:23부터) GitHub Actions가 수집 → 페이지 생성 → GitHub Pages 게시 → 메일
  - GitHub 예약 실행은 몇 시간씩 늦거나 빠지는 일이 있어 05:23~15:23 매시간 예약해 두고, 그날 가장 먼저 도착한 실행만 일합니다. 나머지는 첫 단계(gate)에서 바로 끝나 메일은 하루 한 번만 갑니다(`scripts/gate.py`).
  - 공공데이터포털에 연결되지 않으면 새 서버에서 최대 3번 시도합니다(`scripts/portal.py`, `collect.yml`). 그래도 안 되면 메일 제목에 '새 공고 확인 못 함'으로 알립니다.
  - 나라장터·온비드·누리장터 중 하나라도 못 받은 날은 그날 다음 예약이 다시 시도하고, 메일을 한 번 더 보냅니다.
- 페이지 주소: 저장소 **Settings → Pages** 상단에 표시됩니다.

## 처음 설정 (한 번만)

1. **Settings → Secrets and variables → Actions → New repository secret**
   - Name: `DATA_GO_KR_KEY`
   - Secret: 공공데이터포털 일반 인증키(Decoding)
2. **Settings → Pages → Build and deployment → Source: GitHub Actions**
3. (메일 받기) 같은 Secrets 화면에 세 개를 더 등록합니다. 없으면 메일은 건너뜁니다.
   - `MAIL_USER`: 보내는 Gmail 주소
   - `MAIL_APP_PASSWORD`: Gmail 앱 비밀번호(Google 계정 → 보안 → 2단계 인증 → 앱 비밀번호)
   - `MAIL_TO`: 받는 사람, 여러 명이면 쉼표로 구분

매일 실행과 'Run workflow' 때 메일이 갑니다(오늘 신규 + 3일 안에 마감 + 새로 잡힌 재입찰 예고). 코드만 바꿔 올릴 때는 보내지 않습니다.

**재입찰 예고**: 나라장터 계약정보(조달청 계약정보서비스, 같은 인증키로 활용신청 필요)에서 광고 사업권의 원가조사·광고료 산정 계약을 잡아 페이지 아래쪽(최근 90일)과 메일(그날 처음 잡힌 건)에 보여 줍니다. 기관이 재입찰 전에 맺는 계약이라 몇 주 뒤 온비드 공고가 나올 가능성이 큽니다. 기록은 `data/signals.json`.

## 운영

- 바로 실행: **Actions → 광고 공공입찰 데일리 → Run workflow**
- 키워드 조정: `config/keywords.json`, 지역: `config/regions.json`
- 누적 기록(`data/`)은 실행할 때마다 자동으로 저장됩니다.
- 모든 출처가 실패한 날은 실행이 '실패'로 표시되고 GitHub가 저장소 주인에게 메일을 보냅니다.
- 교통공사 게시판은 보조 출처입니다(같은 공고가 온비드에도 올라옴). 접속이 안 되면 주황색 '미수집'으로 표시됩니다.

## 로컬 실행

```
python scripts/run_daily.py            # 매일 실행 (최근 3일 재조회)
python scripts/run_daily.py --init     # 첫 적재 (최근 60일)
python -m unittest discover -s tests -t .
```
