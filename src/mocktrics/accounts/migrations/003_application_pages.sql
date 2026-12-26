CREATE INDEX applications_by_job ON applications(job_id, created_at DESC, id);
CREATE INDEX reviewed_applications ON applications(id) WHERE source IS NOT NULL;
