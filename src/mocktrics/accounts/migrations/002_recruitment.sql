CREATE TABLE jobs (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    title text NOT NULL,
    description text NOT NULL,
    plan jsonb NOT NULL,
    role text NOT NULL CHECK (role IN ('backend','frontend')),
    level text NOT NULL CHECK (level IN ('intern','junior')),
    duration_min integer NOT NULL CHECK (duration_min > 0),
    is_open boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE applications (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    job_id uuid NOT NULL REFERENCES jobs,
    name text NOT NULL,
    email text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    invitation bytea UNIQUE,
    expires_at timestamptz,
    session_id uuid UNIQUE,
    deadline timestamptz,
    completed boolean NOT NULL DEFAULT false,
    source text CHECK (source IN ('single','council')),
    model_version text,
    recommendation text CHECK (recommendation IN ('strong','weak','moderate','insufficient')),
    UNIQUE(job_id,email),
    CHECK (source IS NULL OR completed)
);

CREATE TABLE recruitment_events (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    occurred_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    actor uuid REFERENCES staff,
    target uuid NOT NULL,
    event text NOT NULL,
    decision text CHECK (decision IN ('advance','reject','hold')),
    note text,
    disagreed boolean,
    CHECK ((decision IS NOT NULL) = (event='decided')),
    CHECK (decision IS NULL OR (actor IS NOT NULL AND note IS NOT NULL AND disagreed IS NOT NULL))
);
CREATE UNIQUE INDEX one_human_decision ON recruitment_events(target) WHERE decision IS NOT NULL;
CREATE INDEX recruitment_history ON recruitment_events(target, occurred_at);
GRANT SELECT, INSERT, UPDATE ON jobs, applications TO mocktrics_app;
GRANT SELECT, INSERT ON recruitment_events TO mocktrics_app;
