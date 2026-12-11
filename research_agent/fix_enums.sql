DO $$
DECLARE
    r RECORD;
    t RECORD;
BEGIN
    FOR t IN SELECT typname FROM pg_type JOIN pg_enum ON pg_type.oid = pg_enum.enumtypid GROUP BY typname
    LOOP
        FOR r IN SELECT enumlabel FROM pg_enum JOIN pg_type ON pg_enum.enumtypid = pg_type.oid WHERE pg_type.typname = t.typname
        LOOP
            BEGIN
                EXECUTE format('ALTER TYPE %I ADD VALUE IF NOT EXISTS %L', t.typname, upper(r.enumlabel));
            EXCEPTION WHEN OTHERS THEN
                -- Do nothing if it already exists or errors
            END;
        END LOOP;
    END LOOP;
END $$;
