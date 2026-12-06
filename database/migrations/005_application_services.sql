SET NAMES utf8mb4;

-- 替换依赖自定义函数的查询视图，再移除旧的可执行业务对象。
CREATE OR REPLACE SQL SECURITY DEFINER VIEW v_loan_details AS
-- 将借阅记录与读者、书目、单册连接，并动态计算状态及逾期天数。
SELECT l.id, l.user_id, c.book_id, l.copy_id, u.name AS reader, c.barcode, b.title,
       l.borrowed_at, l.due_at, l.returned_at, l.renewal_count,
       CASE
           WHEN l.returned_at IS NOT NULL THEN 'returned'
           WHEN l.due_at < CURRENT_TIMESTAMP THEN 'overdue'
           ELSE 'borrowed'
       END AS status,
       (GREATEST(0, TIMESTAMPDIFF(SECOND, l.due_at, COALESCE(l.returned_at, CURRENT_TIMESTAMP))) + 86399) DIV 86400 AS overdue_days
FROM loans l
JOIN users u ON u.id = l.user_id
JOIN book_copies c ON c.id = l.copy_id
JOIN books b ON b.id = c.book_id;

CREATE OR REPLACE SQL SECURITY DEFINER VIEW v_current_loans AS
SELECT id, user_id, reader, barcode, title, borrowed_at, due_at, returned_at,
       status, overdue_days, book_id, copy_id, renewal_count
FROM v_loan_details
WHERE returned_at IS NULL;

DROP TRIGGER IF EXISTS audit_users_insert;
DROP TRIGGER IF EXISTS audit_users_update;
DROP TRIGGER IF EXISTS audit_users_delete;
DROP TRIGGER IF EXISTS audit_categories_insert;
DROP TRIGGER IF EXISTS audit_categories_update;
DROP TRIGGER IF EXISTS audit_categories_delete;
DROP TRIGGER IF EXISTS audit_books_insert;
DROP TRIGGER IF EXISTS audit_books_update;
DROP TRIGGER IF EXISTS audit_books_delete;
DROP TRIGGER IF EXISTS audit_book_copies_insert;
DROP TRIGGER IF EXISTS audit_book_copies_update;
DROP TRIGGER IF EXISTS audit_book_copies_delete;
DROP TRIGGER IF EXISTS audit_borrowing_rules_insert;
DROP TRIGGER IF EXISTS audit_borrowing_rules_update;
DROP TRIGGER IF EXISTS audit_borrowing_rules_delete;
DROP TRIGGER IF EXISTS audit_loans_insert;
DROP TRIGGER IF EXISTS audit_loans_update;
DROP TRIGGER IF EXISTS audit_loans_delete;
DROP TRIGGER IF EXISTS audit_reservations_insert;
DROP TRIGGER IF EXISTS audit_reservations_update;
DROP TRIGGER IF EXISTS audit_reservations_delete;

DROP PROCEDURE IF EXISTS sp_borrow;
DROP PROCEDURE IF EXISTS sp_return;
DROP PROCEDURE IF EXISTS sp_renew;
DROP PROCEDURE IF EXISTS sp_reserve;
DROP PROCEDURE IF EXISTS sp_cancel_reservation;
DROP PROCEDURE IF EXISTS sp_log_change;
DROP FUNCTION IF EXISTS fn_overdue_days;
