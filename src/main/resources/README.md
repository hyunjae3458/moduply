# Spring Boot 설정

| 파일 | 역할 |
|---|---|
| [application.yml](application.yml) | 공통 설정과 기본 프로필 |
| [application-local.yml](application-local.yml) | 로컬 DB, Redis, 파일 저장과 개발용 로그 |
| [application-dev.yml](application-dev.yml) | 개발 서버 설정 |
| [application-prod.yml](application-prod.yml) | RDS와 Redis를 사용하는 운영 설정 |
| [application-lab.yml](application-lab.yml) | 실험 환경의 관측 포트, 커넥션 풀, 검색과 수집 설정 |
| [application-test.yml](application-test.yml) | 자동 테스트의 기본 DB와 외부 연동 설정 |
| [application-data-gen.yml](application-data-gen.yml) | 합성 데이터 생성 여부와 규모 |
| [schema.sql](schema.sql) | 신규 PostgreSQL DB의 테이블, 인덱스와 트리거 |
| [db/](db/README.md) | 기존 DB에 적용하는 변경 스크립트 |
| [logback-spring.xml](logback-spring.xml) | 로그 출력 형식과 대상 |
| [static/index.html](static/index.html) | 브라우저에서 로드하는 화면과 번들 진입점 |

## 로컬 설정

[환경변수 예시](../../../.env.example)에 없는 항목은 루트의 로컬 `.env`에 추가한다. 실제 값은 저장소에 커밋하지 않는다.

- DB는 `POSTGRES_USER_NAME`, `POSTGRES_PASSWORD`, `POSTGRES_DB`를 설정한다. 기본 DB 이름이나 포트를 바꿨다면 `POSTGRES_URL`도 일치시킨다.
- `JWT_SECRET_KEY`는 앱이 요구하는 UTF-8 기준 32바이트 이상으로 준비한다. 초기 관리자는 `ADMIN_EMAIL`, `ADMIN_PASSWORD`로 설정한다.
- Google과 Kakao는 각각 `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `KAKAO_CLIENT_ID`, `KAKAO_CLIENT_SECRET`을 사용한다. 메일은 `SMTP_USERNAME`, `SMTP_PASSWORD`를 사용한다.
- 로컬 파일 저장은 `BINARY_CONTENT_STORAGE_TYPE=local`로 지정한다. 설정 바인딩을 위해 `AWS_S3_REGION`, `AWS_S3_BUCKET`, `TMDB_READ_ACCESS_TOKEN`, `SPORTS_DB_API_KEY`도 확인한다. 비활성화한 외부 기능에는 로컬용 대체값을 사용한다.

[로컬 실행 절차](../../../README.md#로컬-실행)
