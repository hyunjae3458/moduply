-- Existing databases only. Run with psql -X -1 -v ON_ERROR_STOP=1.
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '90s';
LOCK TABLE public.playlist_subscriptions IN SHARE ROW EXCLUSIVE MODE;
ALTER TABLE public.playlists ADD COLUMN IF NOT EXISTS subscriber_count bigint NOT NULL DEFAULT 0;
ALTER TABLE public.playlists ADD CONSTRAINT chk_playlist_subscriber_count CHECK (subscriber_count >= 0);

WITH counts AS (
    SELECT p.id, count(s.id) AS n
    FROM public.playlists p LEFT JOIN public.playlist_subscriptions s ON s.playlist_id = p.id
    GROUP BY p.id
)
UPDATE public.playlists p SET subscriber_count = c.n
FROM counts c WHERE c.id = p.id AND p.subscriber_count <> c.n;

CREATE INDEX idx_playlists_subscriber_count_id ON public.playlists (subscriber_count DESC, id ASC);

CREATE FUNCTION public.sync_playlist_subscriber_count() RETURNS trigger
LANGUAGE plpgsql AS '
BEGIN
    IF TG_OP = ''UPDATE'' AND OLD.playlist_id = NEW.playlist_id THEN
        RETURN NULL;
    END IF;
    IF TG_OP <> ''INSERT'' THEN
        UPDATE public.playlists SET subscriber_count = subscriber_count - 1 WHERE id = OLD.playlist_id;
    END IF;
    IF TG_OP <> ''DELETE'' THEN
        UPDATE public.playlists SET subscriber_count = subscriber_count + 1 WHERE id = NEW.playlist_id;
    END IF;
    RETURN NULL;
END;
';

CREATE TRIGGER maintain_playlist_subscriber_count
AFTER INSERT OR DELETE OR UPDATE OF playlist_id ON public.playlist_subscriptions
FOR EACH ROW EXECUTE FUNCTION public.sync_playlist_subscriber_count();
