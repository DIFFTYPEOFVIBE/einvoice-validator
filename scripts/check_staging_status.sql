-- 1. Did any v2 keys or grace windows get written?
SELECT pepper_version, status, COUNT(*) AS row_count,
       COUNT(grace_expires_at) AS with_grace_window
FROM public.api_keys
GROUP BY 1, 2
ORDER BY 1, 2;

-- 2. Are there unclaimed one-time deliveries?
SELECT COUNT(*) AS unclaimed_deliveries
FROM public.pending_key_deliveries
WHERE claimed_at IS NULL AND expires_at > NOW();

-- 3. How many Stripe events were recorded for deduplication?
SELECT COUNT(*) AS recorded_events, MAX(received_at) AS latest_event_at
FROM public.stripe_webhook_events;
