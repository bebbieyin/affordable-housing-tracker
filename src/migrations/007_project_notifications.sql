CREATE TABLE dbo.notification_baselines (
    source varchar(64) NOT NULL PRIMARY KEY,
    established_at datetime2(6) NOT NULL DEFAULT SYSUTCDATETIME()
);

CREATE TABLE dbo.project_notifications (
    notification_id bigint IDENTITY PRIMARY KEY,
    project_id bigint NOT NULL REFERENCES dbo.projects(project_id),
    run_id uniqueidentifier NOT NULL REFERENCES dbo.collection_runs(run_id),
    message nvarchar(max) NOT NULL,
    created_at datetime2(6) NOT NULL DEFAULT SYSUTCDATETIME(),
    delivered_at datetime2(6) NULL,
    telegram_message_id bigint NULL,
    attempts int NOT NULL DEFAULT 0,
    last_error varchar(128) NULL,
    CONSTRAINT uq_project_notifications_run UNIQUE (project_id, run_id)
);
