-- 001_extensions.sql
-- Enable UUID generation used by every table primary key.

CREATE EXTENSION IF NOT EXISTS pgcrypto;
