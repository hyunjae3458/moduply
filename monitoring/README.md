# 성능 관측

| 파일 | 역할 |
|---|---|
| [prometheus.yml](prometheus.yml) | Spring Boot와 호스트 지표 수집 대상 및 주기 |
| [dashboards/lab.json](dashboards/lab.json) | API 지연, 처리량, DB 커넥션 풀과 서버 자원 패널 |
| [provisioning/datasources/prometheus.yaml](provisioning/datasources/prometheus.yaml) | Grafana 기동 시 Prometheus 연결 등록 |
| [provisioning/dashboards/lab.yaml](provisioning/dashboards/lab.yaml) | Grafana에서 대시보드 파일을 불러올 경로 설정 |
| [hourly.py](hourly.py) | 한국 시간 기준 한 시간의 Prometheus 지표 요약 |
| [baseline.py](baseline.py) | 지정 구간의 API별 요청량과 응답시간 집계 |
| [baseline.sql](baseline.sql) | 데이터 규모 확인과 대표 조회의 실행 계획 분석 |
| [baseline-cloudwatch.py](baseline-cloudwatch.py) | 측정 구간에 해당하는 AWS 자원 지표 조회 |
| [compare-lab.py](compare-lab.py) | k6 응답시간과 같은 시간대 서버 지표 비교 |
| [deploy-lab-dashboard.sh](deploy-lab-dashboard.sh) | 대시보드 검증, 백업과 적용 |

[실험 서버](../infra/lab/README.md)에서는 SSH 터널을 통해 Prometheus와 Grafana에 접속한다. API 응답시간과 HikariCP 대기, DB CPU를 같은 시간 범위에서 비교한다. 장시간 유지되는 SSE 연결은 일반 조회와 분리한다.
