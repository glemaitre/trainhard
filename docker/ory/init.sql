-- hydra database (kratos database is auto-created via POSTGRES_DB)
SELECT 'CREATE DATABASE hydra'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'hydra')\gexec
