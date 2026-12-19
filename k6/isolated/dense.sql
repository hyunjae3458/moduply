-- Only enrich the first 20 playlists. 447 distinct content records stay fixed.
INSERT INTO playlist_contents(id,playlist_id,content_id)
SELECT fixture_id('r',100*i+j),fixture_id('p',i),fixture_id('c',1+((i-1)*5+j-1)%447)
FROM generate_series(1,20) i CROSS JOIN generate_series(6,50) j;
