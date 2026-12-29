-- Safe revert for 03_pepper_rotation.sql (run ONLY after app rollback and snapshot)

-- Step A: Clear grace windows on v1 keys so older auth code won't expire them
UPDATE public.api_keys
SET grace_expires_at = NULL
WHERE pepper_version = 'v1' AND grace_expires_at IS NOT NULL;

-- Step B: Drop rotation-specific indexes (non-blocking)
DROP INDEX CONCURRENTLY IF EXISTS public.idx_api_keys_pepper_version_active;
DROP INDEX CONCURRENTLY IF EXISTS public.idx_api_keys_stripe_subscription_id;

-- Step C (DESTRUCTIVE — only if rolling back to a clean pre-03 schema with 0 v2 rows):
-- Verify 0 rows in the inspection query above before uncommenting.
-- ALTER TABLE public.api_keys
--   DROP COLUMN IF EXISTS grace_expires_at,
--   DROP COLUMN IF EXISTS rotated_at,
--   DROP COLUMN IF EXISTS pepper_version;
