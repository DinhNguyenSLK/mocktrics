-- Preserve existing staff identities and all historical recruitment references.
ALTER TABLE staff DROP CONSTRAINT staff_role_check;
ALTER TABLE staff ADD CONSTRAINT staff_role_check
    CHECK (role IN ('admin','recruiter','candidate'));
DELETE FROM sessions WHERE staff_id IN (SELECT id FROM staff WHERE role='recruiter');
