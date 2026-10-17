CREATE TABLE dbo.subscriber_daily_checks (
    report_date date NOT NULL PRIMARY KEY,
    delivered_at datetime2(6) NULL,
    telegram_message_id bigint NULL,
    attempts int NOT NULL DEFAULT 0,
    last_error varchar(128) NULL
);
