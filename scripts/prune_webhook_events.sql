-- Batched archive + prune for stripe_webhook_events older than 90 days.
-- Uses ctid-bounded CTE batches to minimize lock contention and bloat.

\set batch_size 5000
\set retention_days 90

CREATE OR REPLACE FUNCTION pg_temp.prune_stripe_webhook_events_batch(
    p_batch_size INT,
    p_retention_days INT,
    p_archive BOOLEAN
) RETURNS INT
LANGUAGE plpgsql
AS $$
DECLARE
    v_affected INT := 0;
BEGIN
    IF p_archive THEN
        WITH batch AS (
            SELECT ctid
            FROM stripe_webhook_events
            WHERE received_at < NOW() - make_interval(days => p_retention_days)
            LIMIT p_batch_size
        ),
        deleted AS (
            DELETE FROM stripe_webhook_events e
            USING batch b
            WHERE e.ctid = b.ctid
            RETURNING
                e.event_id,
                e.event_type,
                e.livemode,
                e.status,
                e.received_at,
                e.processed_at
        ),
        archived AS (
            INSERT INTO stripe_webhook_events_archive (
                event_id, event_type, livemode, status, received_at, processed_at
            )
            SELECT
                event_id, event_type, livemode, status, received_at, processed_at
            FROM deleted
            ON CONFLICT (event_id) DO NOTHING
            RETURNING 1
        )
        SELECT COUNT(*) INTO v_affected FROM archived;
    ELSE
        WITH batch AS (
            SELECT ctid
            FROM stripe_webhook_events
            WHERE received_at < NOW() - make_interval(days => p_retention_days)
            LIMIT p_batch_size
        ),
        deleted AS (
            DELETE FROM stripe_webhook_events e
            USING batch b
            WHERE e.ctid = b.ctid
            RETURNING 1
        )
        SELECT COUNT(*) INTO v_affected FROM deleted;
    END IF;

    RETURN v_affected;
END;
$$;

-- Loop in small transactions until fewer than batch_size rows remain
DO $$
DECLARE
    v_batch INT;
    v_total INT := 0;
    v_max_batches INT := 200; -- safety cap per run (up to 1,000,000 rows)
    v_iter INT := 0;
BEGIN
    LOOP
        v_iter := v_iter + 1;
        IF v_iter > v_max_batches THEN
            RAISE NOTICE 'Reached max_batches=% (total_pruned=%). Re-run to continue.', v_max_batches, v_total;
            EXIT;
        END IF;

        v_batch := pg_temp.prune_stripe_webhook_events_batch(5000, 90, TRUE);
        v_total := v_total + v_batch;

        EXIT WHEN v_batch = 0;

        -- Brief yield to keep OLTP traffic smooth
        PERFORM pg_sleep(0.15);
    END LOOP;

    RAISE NOTICE 'stripe_webhook_events pruned_total=% iterations=%', v_total, v_iter;
END
$$;
