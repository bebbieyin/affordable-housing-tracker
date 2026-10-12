CREATE TABLE dbo.collection_runs (
    run_id uniqueidentifier NOT NULL PRIMARY KEY,
    source varchar(64) NOT NULL,
    started_at datetime2(6) NOT NULL,
    finished_at datetime2(6) NOT NULL,
    status varchar(16) NOT NULL CHECK (status IN ('success', 'partial', 'failed')),
    observed_count int NOT NULL,
    error nvarchar(max) NULL,
    commit_sha char(40) NOT NULL
);

CREATE TABLE dbo.projects (
    project_id bigint IDENTITY PRIMARY KEY,
    source varchar(64) NOT NULL,
    identity_key char(64) NOT NULL,
    source_project_id nvarchar(256) NULL,
    source_url nvarchar(2048) NOT NULL,
    application_url nvarchar(2048) NULL,
    name nvarchar(512) NOT NULL,
    scheme nvarchar(64) NOT NULL,
    state nvarchar(128) NULL,
    district nvarchar(128) NULL,
    locality nvarchar(256) NULL,
    application_status varchar(16) NOT NULL
        CHECK (application_status IN ('open', 'closed', 'upcoming', 'unknown')),
    price_min decimal(18,2) NULL,
    price_max decimal(18,2) NULL,
    application_start date NULL,
    application_end date NULL,
    latitude decimal(9,6) NULL,
    longitude decimal(9,6) NULL,
    first_seen datetime2(6) NOT NULL,
    last_seen datetime2(6) NOT NULL,
    last_run_id uniqueidentifier NOT NULL REFERENCES dbo.collection_runs(run_id),
    CONSTRAINT uq_projects_identity UNIQUE (source, identity_key)
);

CREATE TABLE dbo.project_history (
    history_id bigint IDENTITY PRIMARY KEY,
    project_id bigint NOT NULL REFERENCES dbo.projects(project_id),
    run_id uniqueidentifier NOT NULL REFERENCES dbo.collection_runs(run_id),
    observed_at datetime2(6) NOT NULL,
    previous_values nvarchar(max) NOT NULL CHECK (ISJSON(previous_values) = 1),
    current_values nvarchar(max) NOT NULL CHECK (ISJSON(current_values) = 1)
);

CREATE INDEX ix_project_history_project
    ON dbo.project_history(project_id, observed_at);
