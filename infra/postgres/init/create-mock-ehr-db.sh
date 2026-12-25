#!/bin/sh
set -eu

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres <<-'EOSQL'
SELECT 'CREATE DATABASE mock_ehr_dev'
WHERE NOT EXISTS (
    SELECT FROM pg_database WHERE datname = 'mock_ehr_dev'
)\gexec
EOSQL
