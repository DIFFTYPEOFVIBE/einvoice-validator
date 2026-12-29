BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '15s';

-- 1. Preview candidate rows before deletion
SELECT
  event_id,
  received_at,
  status,
  checkout_session_id
FROM public.stripe_webhook_events
WHERE event_id LIKE 'evt_smoke_%'
ORDER BY received_at DESC;

-- 2. Guard against accidental bulk deletes (adjust max_allowed as needed)
DO $$
DECLARE
  v_candidate_count bigint;
  v_max_allowed     constant bigint := 25;
  v_fk_deliveries   bigint := 0;
  v_fk_api_keys     bigint := 0;
BEGIN
  SELECT COUNT(*)
    INTO v_candidate_count
    FROM public.stripe_webhook_events
   WHERE event_id LIKE 'evt_smoke_%';

  IF v_candidate_count = 0 THEN
    RAISE NOTICE 'No evt_smoke_%% rows found; nothing to delete.', '';
    RETURN;
  END IF;

  IF v_candidate_count > v_max_allowed THEN
    RAISE EXCEPTION 'Aborting: found % evt_smoke_%% rows (> % cap). Inspect manually first.',
      v_candidate_count, v_max_allowed;
  END IF;

  -- Check downstream references via checkout_session_id or event_id if present
  IF to_regclass('public.pending_key_deliveries') IS NOT NULL THEN
    EXECUTE $q$
      SELECT COUNT(*)
        FROM public.pending_key_deliveries d
        JOIN public.stripe_webhook_events e
          ON (d.checkout_session_id IS NOT NULL AND d.checkout_session_id = e.checkout_session_id)
          OR (d.stripe_event_id IS NOT NULL AND d.stripe_event_id = e.event_id)
       WHERE e.event_id LIKE 'evt_smoke_%'
    $q$ INTO v_fk_deliveries;
  END IF;

  IF to_regclass('public.api_keys') IS NOT NULL THEN
    EXECUTE $q$
      SELECT COUNT(*)
        FROM public.api_keys k
        JOIN public.stripe_webhook_events e
          ON (k.checkout_session_id IS NOT NULL AND k.checkout_session_id = e.checkout_session_id)
       WHERE e.event_id LIKE 'evt_smoke_%'
    $q$ INTO v_fk_api_keys;
  END IF;

  IF v_fk_deliveries > 0 OR v_fk_api_keys > 0 THEN
    RAISE EXCEPTION 'Aborting: referenced rows found (pending_key_deliveries=%, api_keys=%).',
      v_fk_deliveries, v_fk_api_keys;
  END IF;
END
$$;

-- 3. Perform the guarded delete and return deleted rows for review
DELETE FROM public.stripe_webhook_events
WHERE event_id LIKE 'evt_smoke_%'
  AND NOT EXISTS (
    SELECT 1
      FROM public.pending_key_deliveries d
     WHERE (d.checkout_session_id IS NOT NULL AND d.checkout_session_id = stripe_webhook_events.checkout_session_id)
        OR (d.stripe_event_id IS NOT NULL AND d.stripe_event_id = stripe_webhook_events.event_id)
  )
RETURNING event_id, received_at, status;

-- Deliberately no COMMIT here: review output above, then run COMMIT; or ROLLBACK;
-- COMMIT;
-- ROLLBACK;
