# 실험 서버 배포

이 구성은 [팀 배포](../../README.md)와 별도로 운영한 단일 EC2 환경이다. 운영 비용과 서비스 간 네트워크 변수를 줄이기 위해 앱, Redis, 관측 도구를 한 호스트에 두고 PostgreSQL은 RDS로 분리했다. CPU와 메모리 측정에는 관측 도구의 사용량도 포함된다.

```text
HTTPS → ALB → EC2 사설 포트 18080 → Spring Boot 8080 → RDS PostgreSQL
                                              └→ Redis
Grafana → Prometheus → 앱 관리 포트 9091 / Node Exporter 9100
```

| 파일 | 역할 |
|---|---|
| [compose.yaml](compose.yaml) | 앱, Redis, Prometheus, Grafana, Node Exporter 실행 구성 |
| [plan.sh](plan.sh) | AWS 대상 계정 확인과 Terraform 계획 생성 |
| [check.sh](check.sh) | Terraform 형식, Compose 포트와 관측 설정 검사 |
| [deploy.sh](deploy.sh) | 초기 서버로 파일 전송, 설치, DB 초기화와 기동 |
| [setup.sh](setup.sh) | 서버 패키지, RDS 인증서, 환경 파일과 앱 이미지 준비 |
| [bind-app.sh](bind-app.sh) | 앱을 게시할 EC2 사설 IP 설정 |
| [init_db.py](init_db.py) | 신규 DB에 앱·Spring Batch 스키마와 실행 계정 구성 |
| [verify.sh](verify.sh) | 기동 후 앱과 관측 도구 동작 확인 |
| [inspect.sh](inspect.sh) | 로컬에서 SSH로 서버 상태, 로그와 DB 통계 확인 |
| [activity.py](activity.py) · [synthetic.cron](synthetic.cron) | 합성 사용자 활동과 선택적 실행 일정 |
| [nginx.conf](nginx.conf) · [browser/](browser/README.md) | 이전 프록시와 브라우저 배포 구성 |

## 배포 순서

1. [Terraform](../terraform/README.md)에서 계정, 도메인, 인증서와 접근 범위를 환경에 맞춘다. 계획 검토 후 구축한 서버에 Docker Compose v2와 RDS 인증서를 준비한다.
2. 앱은 `prod,lab` 프로필로 실행한다. [Compose](compose.yaml)의 필수 환경변수는 서버에서 주입한다. 콘텐츠 수집은 활성화되어 있어 TMDB와 SportsDB 설정이 필요하다.
3. 신규 DB는 전용 초기화 절차를 사용한다. 기존 DB에는 새 이미지 기동 전에 [스키마 변경](../../src/main/resources/db/README.md)을 적용한다. 기존 이미지와 업로드 볼륨의 복구 지점을 확인한다.
4. 아래는 관측 도구와 Redis가 실행 중이고 배포할 소스와 설정이 준비된 서버에서 앱만 교체하는 예시다.

```bash
cd ~/lab/infra/lab
sudo docker compose config --quiet
sudo docker compose build app
sudo docker compose up -d --no-deps --wait --wait-timeout 240 app
sudo docker compose ps
curl -fsS http://127.0.0.1:8080/ready
```

ALB 대상 상태, 로그인 후 목록 응답과 [관측 지표](../../monitoring/README.md)를 함께 확인한다. 업로드와 시계열 데이터는 로컬 볼륨에 저장되므로 서버 교체 전 별도 보존이 필요하다.
