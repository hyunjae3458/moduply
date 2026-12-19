-- 운영 데이터는 집계와 실행 계획만 확인한다. psql -X -v ON_ERROR_STOP=1
BEGIN READ ONLY;
SET LOCAL statement_timeout='3s';
select count(*),count(distinct content_id),sum(octet_length(c.description)),count(c.content_img_id) from playlist_contents pc join contents c on c.id=pc.content_id;
select count(*),sum(octet_length(description)),count(content_img_id) from (select * from contents order by created_at desc,id desc limit 20) p;
select count(*) filter(where created_at<'2026-12-19 00:00:00+09'),count(*) from contents;
select count(*) from conversation_user_states;
select count(*) from conversations c left join direct_messages d on d.id=c.last_message_id where c.last_message_id is not null and (d.id is null or d.conversation_id<>c.id);
select count(*) from pg_stat_activity where datname=current_database() and wait_event_type='Lock';
EXPLAIN (ANALYZE,BUFFERS) SELECT * FROM playlists ORDER BY updated_at DESC,id ASC LIMIT 21;
EXPLAIN (ANALYZE,BUFFERS) SELECT * FROM playlists p ORDER BY (select count(*) from playlist_subscriptions s where s.playlist_id=p.id) DESC,p.id LIMIT 21;
EXPLAIN (ANALYZE,BUFFERS) SELECT * FROM contents ORDER BY created_at DESC,id DESC LIMIT 21;
EXPLAIN (ANALYZE,BUFFERS) SELECT count(id) FROM contents;
EXPLAIN (ANALYZE,BUFFERS) SELECT * FROM contents WHERE lower(title) like '%test%' OR lower(description) like '%test%' ORDER BY created_at DESC,id DESC LIMIT 21;
EXPLAIN (ANALYZE,BUFFERS) WITH me AS (SELECT user1_id x FROM conversations LIMIT 1)
SELECT c.id,coalesce(c.last_message_at,c.created_at),u.*,b.*,c.last_message_content,coalesce(s.unread_count,0)
FROM me JOIN conversations c ON c.user1_id=x OR c.user2_id=x
JOIN users u ON (c.user1_id=x AND u.id=c.user2_id) OR (c.user2_id=x AND u.id=c.user1_id)
LEFT JOIN binary_contents b ON b.id=u.profile_img_id
LEFT JOIN conversation_user_states s ON s.conversation_id=c.id AND s.user_id=x
ORDER BY coalesce(c.last_message_at,c.created_at) DESC,c.id DESC LIMIT 21;
ROLLBACK;
