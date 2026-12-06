SET NAMES utf8mb4;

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
