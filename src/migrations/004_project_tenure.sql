ALTER TABLE dbo.projects ADD tenure varchar(16) NULL
    CHECK (tenure IN ('freehold', 'leasehold'));
