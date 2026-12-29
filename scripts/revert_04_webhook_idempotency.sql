-- Safe revert for 04_webhook_idempotency.sql (run ONLY after pausing Stripe retries)

-- Step A: Non-blocking index removal
DROP INDEX CONCURRENTLY IF EXISTS public.idx_stripe_webhook_events_received_at;

-- Step B: Optional constraint removal on pending_key_deliveries
-- ALTER TABLE public.pending_key_deliveries
--   DROP CONSTRAINT IF EXISTS uq_pending_key_deliveries_checkout_session_id;

-- Step C (DESTRUCTIVE — drops webhook replay history; back up first):
-- DROP TABLE IF EXISTS public.stripe_webhook_events;
