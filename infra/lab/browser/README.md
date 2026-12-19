# 이전 브라우저 배포 구성

별도 Nginx 컨테이너를 사용하던 환경의 파일이다. [현재 ALB 구성](../README.md)은 Spring Boot가 정적 파일을 제공한다.

| 파일 | 역할 |
|---|---|
| [browser-install.sh](browser-install.sh) | 브라우저용 프록시 설정 검사와 컨테이너 설치 |
| [browser.conf](browser.conf) | 브라우저 요청을 처리하는 Nginx 설정 |
| [check-browser.py](check-browser.py) | 로그인과 콘텐츠 목록 조회 확인 |
| [sse/](sse/README.md) | 실시간 알림 연결을 처리하는 번들 생성과 검증 |
