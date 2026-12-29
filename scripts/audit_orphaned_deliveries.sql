BEGIN;
SET TRANSACTION READ ONLY;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '15s';

-- 1. Delivery rows referencing a missing stripe_webhook_events record
SELECT
  d.id,
  d.stripe_event_id,
  d.checkout_session_id,
  d.created_at,
  'missing_webhook_event' AS orphan_reason
FROM public.pending_key_deliveries d
LEFT JOIN public.stripe_webhook_events e
  ON (d.stripe_event_id IS NOT NULL AND d.stripe_event_id = e.event_id)
  OR (d.checkout_session_id IS NOT NULL AND d.checkout_session_id = e.checkout_session_id)
WHERE e.event_id IS NULL
  AND (d.stripe_event_id IS NOT NULL OR d.checkout_session_id IS NOT NULL)
ORDER BY d.created_at DESC;

-- 2. Delivery rows referencing a smoke-prefixed event/session or unlinked API key
SELECT
  d.id,
  d.stripe_event_id,
  d.checkout_session_id,
  d.created_at,
  'smoke_or_missing_key' AS orphan_reason
FROM public.pending_key_deliveries d
LEFT JOIN public.api_keys k
  ON d.checkout_session_id IS NOT NULL
 AND d.checkout_session_id = k.checkout_session_id
WHERE d.stripe_event_id LIKE 'evt_smoke_%'
   OR d.checkout_session_id LIKE 'cs_smoke_%'
   OR (d.checkout_session_id IS NOT NULL AND k.checkout_session_id IS NULL)
ORDER BY d.created_at DESC;

-- 3. Scalar gate count (0 = clean)
SELECT COUNT(*) AS orphaned_deliveries_count
FROM public.pending_key_deliveries d
LEFT JOIN public.stripe_webhook_events e
  ON (d.stripe_event_id IS NOT NULL AND d.stripe_event_id = e.event_id)
  OR (d.checkout_session_id IS NOT NULL AND d.checkout_session_id = e.checkout_session_id)
WHERE e.event_id IS NULL
   OR d.stripe_event_id LIKE 'evt_smoke_%'
   OR d.checkout_session_id LIKE 'cs_smoke_%';

COMMIT;
