-- Phase 3 ONLY: wipes and recreates the empty project database.
-- Needed once, because Phase 2 created tables with Django's default user table.
-- WARNING: deletes everything in ai_interview_db. Safe right now (no real data yet).
DROP DATABASE IF EXISTS ai_interview_db;
CREATE DATABASE ai_interview_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;
