SET NAMES utf8mb4;

CREATE OR REPLACE SQL SECURITY DEFINER VIEW v_copy_status AS
-- 流通状态按遗失或报废、已借出、书目停用、在架的顺序判定。
SELECT c.id, c.book_id, c.barcode, c.location, c.inventory_status, b.title,
       CASE
           WHEN c.inventory_status <> 'circulating' THEN c.inventory_status
           WHEN l.id IS NOT NULL THEN 'borrowed'
           WHEN NOT b.is_active THEN 'inactive'
           ELSE 'available'
       END AS status,
       l.id AS active_loan_id, b.is_active AS book_active
FROM book_copies c
JOIN books b ON c.book_id = b.id
LEFT JOIN loans l ON l.active_copy_id = c.id;
