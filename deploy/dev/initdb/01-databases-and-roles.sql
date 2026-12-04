-- Runs once, when the development database volume is first created (delete the volume to run it again:
-- `docker compose -f deploy/compose.dev.yml down -v`).
-- pytest uses kpp_test (TEST_DATABASE_URL). The roles mirror production (architecture.md §5): `kpp` owns the schema and
-- runs migrations; the API connects as kpp_app. Development passwords only.
CREATE DATABASE kpp_test OWNER kpp;
CREATE ROLE kpp_app LOGIN PASSWORD 'kpp_app';
CREATE ROLE kpp_console_ro LOGIN PASSWORD 'kpp_console_ro';
CREATE ROLE kpp_console_rw LOGIN PASSWORD 'kpp_console_rw';
