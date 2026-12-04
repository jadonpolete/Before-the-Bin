-- Run in MySQL as an administrator. Replace the sample credential before using.
CREATE DATABASE IF NOT EXISTS before_the_bin CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS 'beforebin_app'@'localhost' IDENTIFIED BY 'REPLACE_WITH_A_STRONG_PASSWORD';
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES ON before_the_bin.* TO 'beforebin_app'@'localhost';
-- For production after first table creation, revoke CREATE, ALTER, INDEX, REFERENCES if not needed:
-- REVOKE CREATE, ALTER, INDEX, REFERENCES ON before_the_bin.* FROM 'beforebin_app'@'localhost';
