-- Counters reset in this disposable database after each warmup.
WITH measured AS (
  SELECT CASE
    WHEN query ILIKE '% from playlists %' AND query NOT ILIKE '%order by%' THEN 'total'
    WHEN query ILIKE '% from playlists %' THEN 'page'
    WHEN query ILIKE '% from users %' AND query ILIKE '%join binary_contents%' THEN 'owner'
    WHEN query ILIKE '% from users %' THEN 'auth'
    WHEN query ILIKE '% from playlist_contents %' THEN 'links'
    WHEN query ILIKE '% from contents %' THEN 'contents'
    WHEN query ILIKE '% from playlist_subscriptions %' AND query ILIKE '%count(%' THEN 'subscription_count'
    WHEN query ILIKE '% from playlist_subscriptions %' THEN 'subscriptions'
  END AS kind, calls, total_exec_time, rows, shared_blks_hit,shared_blks_read
  FROM pg_stat_statements
  WHERE dbid=(select oid from pg_database where datname=current_database())
    AND query ~* '^select ' AND query NOT ILIKE '%pg_stat_statements%'
)
SELECT kind,sum(calls),round(sum(total_exec_time)::numeric,3),sum(rows),
       sum(shared_blks_hit),sum(shared_blks_read)
FROM measured WHERE kind IS NOT NULL GROUP BY kind ORDER BY kind;
