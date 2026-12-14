-- Run the WHOLE file in Engram SQL Editor. Uses a uniquely named synthetic queue.
-- Function lives only in the SQL session's temporary schema.
-- Success removes the test queue; a failure rolls back this statement's writes.
-- Single-session smoke only: concurrency, crash recovery and fencing need later tests.
CREATE OR REPLACE FUNCTION pg_temp.engram_queue_smoke()
RETURNS TABLE (check_name text, passed boolean)
LANGUAGE plpgsql AS $$
DECLARE
    q text := 'phase00_' || replace(gen_random_uuid()::text, '-', '');
    id bigint;
    item record;
    n bigint;
BEGIN
    PERFORM pgmq.create(q);

    -- Exception block is a PostgreSQL subtransaction: enqueue must roll back.
    BEGIN
        PERFORM pgmq.send(q, '{"synthetic":true,"case":"rollback"}'::jsonb);
        RAISE SQLSTATE 'ZX001' USING MESSAGE = 'Intentional rollback';
    EXCEPTION WHEN SQLSTATE 'ZX001' THEN
        NULL;
    END;
    SELECT count(*) INTO n FROM pgmq.read(q, 60, 10);
    IF n <> 0 THEN RAISE EXCEPTION 'FAIL: enqueue rollback'; END IF;
    RETURN QUERY SELECT 'enqueue_rollback'::text, true;

    SELECT * INTO STRICT id FROM pgmq.send(q, '{"synthetic":true,"case":"delivery"}'::jsonb);
    SELECT * INTO STRICT item FROM pgmq.read(q, 60, 1);
    IF item.msg_id IS DISTINCT FROM id OR item.read_ct <> 1
       OR item.message IS DISTINCT FROM '{"synthetic":true,"case":"delivery"}'::jsonb
    THEN RAISE EXCEPTION 'FAIL: delivery or payload'; END IF;
    RETURN QUERY SELECT 'send_and_read'::text, true;

    SELECT count(*) INTO n FROM pgmq.read(q, 60, 1);
    IF n <> 0 THEN RAISE EXCEPTION 'FAIL: visibility timeout'; END IF;
    RETURN QUERY SELECT 'hidden_during_visibility_timeout'::text, true;

    -- Make this one message eligible immediately; no waiting or polling.
    PERFORM pgmq.set_vt(q, id, 0);
    SELECT * INTO STRICT item FROM pgmq.read(q, 60, 1);
    IF item.msg_id IS DISTINCT FROM id OR item.read_ct <> 2
    THEN RAISE EXCEPTION 'FAIL: redelivery'; END IF;
    RETURN QUERY SELECT 'redelivery_after_visibility_reset'::text, true;

    IF pgmq.delete(q, id) IS DISTINCT FROM true
    THEN RAISE EXCEPTION 'FAIL: acknowledgement'; END IF;
    SELECT count(*) INTO n FROM pgmq.read(q, 60, 1);
    IF n <> 0 THEN RAISE EXCEPTION 'FAIL: queue not empty after acknowledgement'; END IF;
    RETURN QUERY SELECT 'acknowledgement_removes_message'::text, true;

    IF pgmq.drop_queue(q) IS DISTINCT FROM true
    THEN RAISE EXCEPTION 'FAIL: test queue cleanup'; END IF;
    IF EXISTS (SELECT 1 FROM pgmq.list_queues() AS existing WHERE existing.queue_name = q)
    THEN RAISE EXCEPTION 'FAIL: queue metadata remains'; END IF;
    RETURN QUERY SELECT 'test_queue_cleanup'::text, true;
END;
$$;

SELECT * FROM pg_temp.engram_queue_smoke();
