-- 002_users.sql
-- users.vendor_id is created without a foreign key. The FK is added in 003
-- after vendors exists.

CREATE TABLE users (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email text NOT NULL,
    password_hash text NOT NULL,
    role text NOT NULL,
    vendor_id uuid,
    failed_login_count integer NOT NULL DEFAULT 0,
    locked_until timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT users_email_unique UNIQUE (email),
    CONSTRAINT users_email_lowercase CHECK (email = lower(email)),
    CONSTRAINT users_role_check CHECK (role IN ('vendor', 'admin')),
    CONSTRAINT users_failed_login_count_check CHECK (failed_login_count >= 0),
    CONSTRAINT users_vendor_role_check CHECK (
        (role = 'admin' AND vendor_id IS NULL)
        OR (role = 'vendor')
    )
);

CREATE UNIQUE INDEX users_vendor_id_uidx
    ON users (vendor_id)
    WHERE vendor_id IS NOT NULL;
