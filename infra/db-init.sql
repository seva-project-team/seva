-- Runs once when the database container is first created.
-- Two roles: seva_owner owns the tables (used only by migrations);
-- seva_app is what the API and worker use. Because seva_app does not own the
-- tables, PostgreSQL row-level security applies to every query it makes.
-- Passwords here are for the local demo only.
CREATE ROLE seva_owner LOGIN PASSWORD 'seva_owner';
CREATE ROLE seva_app LOGIN PASSWORD 'seva_app';
CREATE DATABASE seva OWNER seva_owner;
\connect seva
CREATE EXTENSION IF NOT EXISTS btree_gist;
GRANT USAGE ON SCHEMA public TO seva_app;
