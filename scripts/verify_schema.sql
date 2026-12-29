-- Schema drift verification for api_keys, pending_key_deliveries, and stripe_webhook_events.
-- Exits non-zero via RAISE EXCEPTION if any required table, constraint, index,
-- column type, NOT NULL flag, or foreign key diverges from expected DDL.

DO $$
DECLARE
    missing_objects TEXT[] := ARRAY[]::TEXT[];
    expected_api_key_columns CONSTANT TEXT[][] := ARRAY[
        ARRAY['id', 'bigint', 'true'],
        ARRAY['key_prefix', 'text', 'true'],
        ARRAY['key_hash', 'text', 'true'],
        ARRAY['pepper_version', 'text', 'true'],
        ARRAY['tier', 'text', 'true'],
        ARRAY['rpm_limit', 'integer', 'true'],
        ARRAY['allow_autofix', 'boolean', 'true'],
        ARRAY['status', 'text', 'true'],
        ARRAY['created_at', 'timestamp with time zone', 'true'],
        ARRAY['rotated_at', 'timestamp with time zone', 'false'],
        ARRAY['grace_expires_at', 'timestamp with time zone', 'false']
    ];
    expected_delivery_columns CONSTANT TEXT[][] := ARRAY[
        ARRAY['id', 'bigint', 'true'],
        ARRAY['checkout_session_id', 'text', 'true'],
        ARRAY['stripe_customer_id', 'text', 'true'],
        ARRAY['api_key_id', 'bigint', 'true'],
        ARRAY['one_time_secret', 'text', 'true'],
        ARRAY['expires_at', 'timestamp with time zone', 'true'],
        ARRAY['claimed_at', 'timestamp with time zone', 'false']
    ];
    i INT;
    exp_col TEXT;
    exp_type TEXT;
    exp_notnull BOOLEAN;
    actual_type TEXT;
    actual_notnull BOOLEAN;
BEGIN
    -- 1. Base table guards
    IF to_regclass('public.api_keys') IS NULL THEN
        RAISE EXCEPTION 'Missing required table: public.api_keys';
    END IF;

    IF to_regclass('public.pending_key_deliveries') IS NULL THEN
        RAISE EXCEPTION 'Missing required table: public.pending_key_deliveries';
    END IF;

    IF to_regclass('public.stripe_webhook_events') IS NULL THEN
        missing_objects := array_append(missing_objects, 'table:stripe_webhook_events');
    END IF;

    -- 2. Constraints (PK, UNIQUE, FK)
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'stripe_webhook_events_pkey'
          AND conrelid = 'public.stripe_webhook_events'::regclass
          AND contype = 'p'
    ) THEN
        missing_objects := array_append(missing_objects, 'constraint:stripe_webhook_events_pkey');
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'uq_pending_key_deliveries_checkout_session_id'
          AND conrelid = 'public.pending_key_deliveries'::regclass
          AND contype = 'u'
    ) THEN
        missing_objects := array_append(missing_objects, 'constraint:uq_pending_key_deliveries_checkout_session_id');
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint c
        JOIN pg_attribute a_src
          ON a_src.attrelid = c.conrelid
         AND a_src.attnum = ANY (c.conkey)
        JOIN pg_attribute a_dst
          ON a_dst.attrelid = c.confrelid
         AND a_dst.attnum = ANY (c.confkey)
        WHERE c.conrelid = 'public.pending_key_deliveries'::regclass
          AND c.confrelid = 'public.api_keys'::regclass
          AND c.contype = 'f'
          AND array_length(c.conkey, 1) = 1
          AND a_src.attname = 'api_key_id'
          AND a_dst.attname = 'id'
    ) THEN
        missing_objects := array_append(
            missing_objects,
            'fk:pending_key_deliveries.api_key_id->api_keys.id'
        );
    END IF;

    -- 3. Indexes
    IF NOT EXISTS (
        SELECT 1
        FROM pg_indexes
        WHERE schemaname = 'public'
          AND tablename = 'api_keys'
          AND indexname = 'idx_api_keys_pepper_version_active'
    ) THEN
        missing_objects := array_append(missing_objects, 'index:idx_api_keys_pepper_version_active');
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM pg_indexes
        WHERE schemaname = 'public'
          AND tablename = 'api_keys'
          AND indexname = 'idx_api_keys_stripe_subscription_id'
    ) THEN
        missing_objects := array_append(missing_objects, 'index:idx_api_keys_stripe_subscription_id');
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM pg_indexes
        WHERE schemaname = 'public'
          AND tablename = 'stripe_webhook_events'
          AND indexname = 'idx_stripe_webhook_events_received_at'
    ) THEN
        missing_objects := array_append(missing_objects, 'index:idx_stripe_webhook_events_received_at');
    END IF;

    -- 4. api_keys column types & NOT NULL constraints
    FOR i IN 1 .. array_length(expected_api_key_columns, 1) LOOP
        exp_col := expected_api_key_columns[i][1];
        exp_type := expected_api_key_columns[i][2];
        exp_notnull := expected_api_key_columns[i][3]::BOOLEAN;

        SELECT format_type(a.atttypid, a.atttypmod), a.attnotnull
        INTO actual_type, actual_notnull
        FROM pg_attribute a
        WHERE a.attrelid = 'public.api_keys'::regclass
          AND a.attname = exp_col
          AND a.attnum > 0
          AND NOT a.attisdropped;

        IF NOT FOUND THEN
            missing_objects := array_append(missing_objects, format('column:api_keys.%s', exp_col));
        ELSE
            IF actual_type IS DISTINCT FROM exp_type THEN
                missing_objects := array_append(
                    missing_objects,
                    format('type:api_keys.%s (expected %s, got %s)', exp_col, exp_type, actual_type)
                );
            END IF;
            IF actual_notnull IS DISTINCT FROM exp_notnull THEN
                missing_objects := array_append(
                    missing_objects,
                    format('notnull:api_keys.%s (expected %s, got %s)', exp_col, exp_notnull, actual_notnull)
                );
            END IF;
        END IF;
    END LOOP;

    -- 5. pending_key_deliveries column types & NOT NULL constraints
    FOR i IN 1 .. array_length(expected_delivery_columns, 1) LOOP
        exp_col := expected_delivery_columns[i][1];
        exp_type := expected_delivery_columns[i][2];
        exp_notnull := expected_delivery_columns[i][3]::BOOLEAN;

        SELECT format_type(a.atttypid, a.atttypmod), a.attnotnull
        INTO actual_type, actual_notnull
        FROM pg_attribute a
        WHERE a.attrelid = 'public.pending_key_deliveries'::regclass
          AND a.attname = exp_col
          AND a.attnum > 0
          AND NOT a.attisdropped;

        IF NOT FOUND THEN
            missing_objects := array_append(missing_objects, format('column:pending_key_deliveries.%s', exp_col));
        ELSE
            IF actual_type IS DISTINCT FROM exp_type THEN
                missing_objects := array_append(
                    missing_objects,
                    format('type:pending_key_deliveries.%s (expected %s, got %s)', exp_col, exp_type, actual_type)
                );
            END IF;
            IF actual_notnull IS DISTINCT FROM exp_notnull THEN
                missing_objects := array_append(
                    missing_objects,
                    format('notnull:pending_key_deliveries.%s (expected %s, got %s)', exp_col, exp_notnull, actual_notnull)
                );
            END IF;
        END IF;
    END LOOP;

    IF array_length(missing_objects, 1) > 0 THEN
        RAISE EXCEPTION 'Schema drift detected: %', array_to_string(missing_objects, ', ');
    END IF;
END
$$;

