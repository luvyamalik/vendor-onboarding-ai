-- 005_vendors_current_submission_fk.sql
-- Add the vendors.current_submission_id foreign key only after submissions exists.

ALTER TABLE vendors
    ADD CONSTRAINT vendors_current_submission_id_fkey
    FOREIGN KEY (current_submission_id) REFERENCES submissions (id);
