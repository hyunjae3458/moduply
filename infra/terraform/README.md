# AWS 실험 환경

서울 리전에 앱 서버 한 대와 비공개 PostgreSQL을 두고, HTTPS 요청은 ALB에서 앱 서버로 전달한다.

| 파일 | 역할 |
|---|---|
| [versions.tf](versions.tf) | Terraform 버전과 AWS 공급자 설정 |
| [.terraform.lock.hcl](.terraform.lock.hcl) | 공급자 버전과 체크섬 고정 |
| [main.tf](main.tf) | VPC, 서브넷, 라우팅과 앱·DB 사이의 접근 규칙 |
| [compute.tf](compute.tf) | EC2, RDS, SSH 키와 접속에 필요한 출력값 |
| [agents.tf](agents.tf) | Route 53, ACM 인증서, ALB와 앱 대상 그룹 |
| [monitoring.tf](monitoring.tf) | RDS 지표를 보여주는 CloudWatch 대시보드 |
| [network.tftest.hcl](network.tftest.hcl) | 네트워크 분리와 접근 범위 검증 |

도메인과 인증서, 대상 계정, 관리자 접근 범위는 환경별로 확인한다. 상태 파일, 실행 계획, 로컬 SSH 예외 규칙은 공유하지 않는다. [서버 구성과 배포](../lab/README.md)
