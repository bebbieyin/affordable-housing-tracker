ALTER TABLE dbo.projects ADD retrieval_status varchar(16) NOT NULL
    CONSTRAINT df_projects_retrieval_status DEFAULT 'success' WITH VALUES;

EXEC(N'ALTER TABLE dbo.projects ADD CONSTRAINT ck_projects_retrieval_status
    CHECK (retrieval_status IN (''success'', ''missing'', ''error''))');
