# 플레이리스트 격리 실험

| 파일 | 역할 |
|---|---|
| [run.py](run.py) | 로컬 앱과 임시 PostgreSQL·Redis 기동 및 정리 |
| [seed.sql](seed.sql) | 합성 콘텐츠, 플레이리스트와 구독 관계 생성 |
| [grow.sql](grow.sql) | 전체 목록을 늘리는 첫 단계와 연결 수 정규화 |
| [dense.sql](dense.sql) | 첫 페이지 플레이리스트의 콘텐츠 연결 수 확대 |
| [experiment.py](experiment.py) | 데이터 규모별 예열, 조회 검증과 측정 |
| [measure.sql](measure.sql) | 쿼리별 실행 횟수, 소요 시간과 버퍼 접근 집계 |
| [verify.py](verify.py) | 데이터 규모 실험의 HTTP 표본과 SQL 통계 검산 |
| [playlist_b.py](playlist_b.py) | 요청률 단계별 측정과 최신순·구독자순 교차 비교 |
| [report_b.py](report_b.py) | 단계별 결과를 검산하고 Markdown 표로 변환 |
| [ranking.py](ranking.py) | PostgreSQL에서 정렬 방식별 조회와 동시 구독·취소 비용 비교 |

## 실행

저장소 루트에서 실행한다. 앱 실험에는 macOS의 `sandbox-exec`, Java 17, Python 3, k6와 Docker Desktop의 `desktop-linux` 컨텍스트가 필요하다. 로컬에 `postgres:18.6-bookworm`과 `redis:8` 이미지를 준비한다.

```bash
./gradlew bootJar
python3 -B k6/isolated/run.py --check
caffeinate -i python3 -B k6/isolated/run.py --compare-sort
```

`--check`는 기동과 시드 생성을 확인한다. `--compare-sort`는 7만 개에서 최신순과 구독자순을 두 차례씩 측정한다. 결과는 `build/sort-test/`에 기록된다. DB 단독 비교는 `python3 -B k6/isolated/ranking.py`로 실행하며 결과는 `build/ranking/`에 저장된다. [설계와 측정 결과](../../docs/playlist-ranking.md)
