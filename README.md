# 구미 지원사업 공고판
기업마당(중소벤처기업부) 지원사업 공고 API를 매일 수집해 정적 웹페이지로 보여줍니다.

## 시작하기
1. 공공데이터포털에서 「중소기업 지원사업 공고 조회 서비스」(데이터 15157820) 활용신청 후 인증키 발급
2. 활용신청 상세 화면의 **요청 URL**을 `API_URL`로, 인증키 파라미터 이름이 다르면 `KEY_PARAM`으로 지정
3. 로컬 실행: `API_KEY=... API_URL=... python collector.py` → `data.json` 생성
4. `index.html` + `data.json`을 정적 호스팅(GitHub Pages 등)에 올리기
5. 자동 갱신: GitHub 저장소에 secret `API_KEY`, variable `API_URL` 등록 (`.github/workflows/collect.yml`)

## 확인 필요
- 응답 필드명은 공식 명세로 확인하지 못해 `collector.py`의 `FIELDS`에 후보를 넣어 두었습니다. 첫 실행 후 비는 칸이 있으면 이 표를 고치세요.
- 이용 조건: 출처 표시 + 변경 금지. 공고 원문은 `raw`에 그대로 저장하고 화면에 출처를 표기합니다.
