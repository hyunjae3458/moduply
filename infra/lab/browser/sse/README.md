# 브라우저 SSE 번들

이전 브라우저 배포 환경에서 실시간 알림 연결을 관리하는 파일이다.

| 파일 | 역할 |
|---|---|
| [store.js](store.js) | SSE 연결 유지, 해제와 재연결 처리 |
| [build.py](build.py) · [bundle.sha256](bundle.sha256) | 원본 번들 체크섬 확인과 번들 생성 |
| [test.cjs](test.cjs) · [integration.cjs](integration.cjs) | 연결 동작과 번들 통합 검사 |
| [browser.conf](browser.conf) · [browser.before](browser.before) | 적용할 프록시 설정과 변경 전 대조본 |
| [deploy.sh](deploy.sh) | 배포 파일 준비와 서버 전송 |
| [release.sh](release.sh) | 서버 설정 확인, 교체와 복구 |
| [verify.py](verify.py) | 인증, 정적 파일, SSE와 서비스 상태 확인 |
