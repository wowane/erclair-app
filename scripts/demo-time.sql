-- Brings a kept demo dataset (scripts/demo.py) back to "just seeded": every date moves forward by the same
-- amount, so the last file arrived a minute ago. Relative times ("2 min ago"), live imports and the camera's
-- last connection then look the same on every run of `make screenshots`, however old the data is.
-- Run by scripts/screenshots.sh, as the database owner (it also writes SFTPGo's schema).
DO $$
DECLARE
  delta interval;
  col record;
BEGIN
  SELECT now() - interval '1 minute' - max(received_at) INTO delta FROM import_events;
  IF delta IS NULL OR delta <= interval '0' THEN
    RETURN;
  END IF;
  -- Every date of the app, capture times included (the fake RAW files are "shot" when sent): the order
  -- of the photos is kept. Generated columns (photos.sort_at) follow on their own.
  FOR col IN
    SELECT table_name, column_name FROM information_schema.columns
    WHERE table_schema = 'public' AND data_type = 'timestamp with time zone' AND is_generated = 'NEVER'
  LOOP
    EXECUTE format('UPDATE public.%I SET %I = %I + $1', col.table_name, col.column_name, col.column_name)
      USING delta;
  END LOOP;
  -- SFTPGo keeps its dates as epoch milliseconds, 0 for never.
  UPDATE sftpgo.users SET
    last_login = CASE WHEN last_login > 0 THEN last_login + extract(epoch FROM delta)::bigint * 1000 ELSE 0 END,
    first_upload = CASE WHEN first_upload > 0 THEN first_upload + extract(epoch FROM delta)::bigint * 1000 ELSE 0 END,
    first_download = CASE WHEN first_download > 0 THEN first_download + extract(epoch FROM delta)::bigint * 1000 ELSE 0 END;
END $$;
