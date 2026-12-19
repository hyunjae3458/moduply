-- Executed only inside the ephemeral PostgreSQL container.
DO $$ BEGIN
  IF current_database() <> 'playlist_fixture' THEN RAISE EXCEPTION 'wrong DB'; END IF;
END $$;
-- The same 20 playlists stay at the front as older rows are added.
BEGIN;
DELETE FROM playlist_contents WHERE id IN (fixture_id('r',106),fixture_id('r',206));
SELECT add_lists(8,70);
COMMIT;
