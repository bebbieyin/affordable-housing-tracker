ALTER TABLE dbo.projects DROP CONSTRAINT ck_projects_retrieval_status;

ALTER TABLE dbo.projects ADD CONSTRAINT ck_projects_retrieval_status
    CHECK (retrieval_status IN ('success', 'missing', 'error', 'deprecated'));
