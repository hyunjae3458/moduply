# k6 성능 테스트

| 파일 | 역할 |
|---|---|
| [lab-baseline.js](lab-baseline.js) | 목록별 비교, 단계별 요청 증가, 이용 흐름과 데이터 규모 실험 |
| [lab-baseline.test.cjs](lab-baseline.test.cjs) | 네트워크 요청 없이 시나리오와 계정 순환 규칙 확인 |
| [isolated/](isolated/README.md) | 로컬 임시 DB에서 플레이리스트 데이터 생성과 성능 비교 |
| [prometheus.yml](prometheus.yml) | k6용 Compose 환경의 Prometheus 설정 |
| [korean-html-report.js](korean-html-report.js) | 측정 결과를 한국어 HTML 보고서로 변환 |
| [content-list-default.js](content-list-default.js) · [content-find-default.js](content-find-default.js) | 콘텐츠 목록·상세 조회 |
| [content-create.js](content-create.js) · [user-content-browse.js](user-content-browse.js) | 콘텐츠 생성과 탐색 흐름 |
| [conversation-list-default.js](conversation-list-default.js) · [review-list-default.js](review-list-default.js) | 대화방·리뷰 목록 조회 |
| [follow-create.js](follow-create.js) · [user-profile-update.js](user-profile-update.js) | 팔로우 생성과 프로필 변경 |

저장소 루트에서 `node k6/lab-baseline.test.cjs`로 오프라인 검사를 실행한다. 데이터 생성과 쓰기 실험에는 격리된 환경을 사용한다.
