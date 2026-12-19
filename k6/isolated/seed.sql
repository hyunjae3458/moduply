-- Only the private disposable database created by run.py.
DO $$ BEGIN
  IF current_database() <> 'playlist_fixture' THEN RAISE EXCEPTION 'wrong DB'; END IF;
END $$;
CREATE FUNCTION fixture_id(t text, i int) RETURNS uuid LANGUAGE SQL IMMUTABLE
AS $$ SELECT md5(t || i::text)::uuid $$;
INSERT INTO contents(id,type,title,description,thumbnail_url)
SELECT fixture_id('c',i),'movie','Item '||lpad(i::text,5,'0'),repeat('가',80),
       '/synthetic/'||lpad(i::text,5,'0') FROM generate_series(1,447) i;

CREATE FUNCTION add_lists(lo int, hi int) RETURNS void LANGUAGE plpgsql AS $$
BEGIN
  INSERT INTO playlists(id,owner_id,title,description,created_at,updated_at)
  SELECT fixture_id('p',i),u.id,'List '||lpad(i::text,6,'0'),repeat('나',30),
         '2026-01-01'::timestamptz-i*interval '1 second',
         '2026-01-01'::timestamptz-i*interval '1 second'
  FROM generate_series(lo,hi) i JOIN
    (SELECT id,row_number() over(order by email) n FROM users WHERE role='USER') u
    ON u.n=1+(i-1)%4;
  INSERT INTO playlist_contents(id,playlist_id,content_id)
  SELECT fixture_id('r',100*i+j),fixture_id('p',i),fixture_id('c',1+((i-1)*5+j-1)%447)
  FROM generate_series(lo,hi) i CROSS JOIN generate_series(1,5) j;
  INSERT INTO playlist_subscriptions(id,playlist_id,subscriber_id)
  SELECT fixture_id('s',i),fixture_id('p',i),u.id
  FROM generate_series(lo,hi) i JOIN
    (SELECT id,row_number() over(order by email) n FROM users WHERE role='USER') u
    ON u.n=1+i%4;
END $$;
SELECT add_lists(1,7);
INSERT INTO playlist_contents(id,playlist_id,content_id)
SELECT fixture_id('r',100*i+6),fixture_id('p',i),fixture_id('c',100+i)
FROM generate_series(1,2) i;
INSERT INTO playlist_subscriptions(id,playlist_id,subscriber_id)
SELECT fixture_id('extra',i),fixture_id('p',i),u.id FROM generate_series(1,2) i JOIN
  (SELECT id,row_number() over(order by email) n FROM users WHERE role='USER') u
  ON u.n=i+2;
