# PostgreSQL 스키마 변경

[playlist-subscriber-count.sql](playlist-subscriber-count.sql)은 기존 구독 관계를 집계해 카운터를 채우고, 정렬 인덱스와 구독 변경 트리거를 만든다.

- **신규 DB**는 [schema.sql](../schema.sql)에 같은 구성이 포함돼 있다. 이관 스크립트를 중복 실행하지 않는다.
- **기존 DB**는 새 앱 시작 전에 한 번만 적용한다. 대상 DB와 백업·복구 수단을 확인하고 테이블 잠금으로 조회와 쓰기가 차단될 수 있는 점검 시간에 실행한다.

저장소 루트에서 대상 연결을 지정한 PostgreSQL 클라이언트로 실행한다. 한 트랜잭션에서 오류가 발생하면 변경 전체가 롤백된다.

```bash
psql -X -1 -v ON_ERROR_STOP=1 -f src/main/resources/db/playlist-subscriber-count.sql
```

전환 전에 불일치가 0건인지 확인한다.

```sql
SELECT count(*) AS mismatches
FROM playlists p
LEFT JOIN (
  SELECT playlist_id, count(*) AS n FROM playlist_subscriptions GROUP BY playlist_id
) s ON s.playlist_id = p.id
WHERE p.subscriber_count <> coalesce(s.n, 0);
```

이전 앱으로 복귀해도 트리거는 유지된다. 트리거를 생략하는 대량 적재 후에는 원본 구독 관계와 다시 대조한다.
