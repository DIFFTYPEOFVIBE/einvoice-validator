BEGIN;
SET TRANSACTION READ ONLY;

-- 1. Summary counts by event_id and age
SELECT
  event_id,
  COUNT(*) AS row_count,
  MIN(received_at) AS first_seen_at,
  MAX(received_at) AS last_seen_at
FROM public.stripe_webhook_events
WHERE event_id LIKE 'evt_smoke_%'
GROUP BY event_id
ORDER BY last_seen_at DESC;

-- 2. Recent individual rows (adjust LIMIT if needed)
SELECT *
FROM public.stripe_webhook_events
WHERE event_id LIKE 'evt_smoke_%'
ORDER BY received_at DESC
LIMIT 50;

COMMIT;
