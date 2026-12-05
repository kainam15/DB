SET NAMES utf8mb4;

CREATE OR REPLACE SQL SECURITY DEFINER VIEW v_current_loans AS
SELECT id, user_id, reader, barcode, title, borrowed_at, due_at, returned_at,
       status, overdue_days, book_id, copy_id, renewal_count
FROM v_loan_details
WHERE returned_at IS NULL;
