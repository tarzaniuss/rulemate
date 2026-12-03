-- Створює другу БД для тестів (основна rulesapp створюється через POSTGRES_DB).
-- Скрипт виконується один раз, коли том pgdata порожній.
CREATE DATABASE rulesapp_test OWNER rulesapp;
