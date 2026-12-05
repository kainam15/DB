SET NAMES utf8mb4;
USE library;

-- 只在新建库时导入，已有库的借阅规则由管理员维护。
INSERT INTO borrowing_rules (id, max_books, loan_days)
VALUES (1, 5, 30);
