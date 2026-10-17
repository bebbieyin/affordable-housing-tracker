ALTER TABLE dbo.project_notifications ADD alert_type varchar(16) NULL;

EXEC(N'UPDATE dbo.project_notifications
SET alert_type = CASE
    WHEN message LIKE N''🔔 Open project updated%'' THEN ''update''
    ELSE ''opening''
END');

UPDATE dbo.project_notifications
SET message = STUFF(message, 1, LEN(N'🏡 Applications open'), N'🏡 New Project')
WHERE delivered_at IS NULL AND message LIKE N'🏡 Applications open%';

EXEC(N'ALTER TABLE dbo.project_notifications
    ALTER COLUMN alert_type varchar(16) NOT NULL');
EXEC(N'ALTER TABLE dbo.project_notifications ADD CONSTRAINT ck_notification_alert_type
    CHECK (alert_type IN (''opening'', ''update''))');
