SET NAMES utf8mb4;

DELIMITER $$

CREATE FUNCTION fn_overdue_days(p_due DATETIME, p_reference DATETIME)
RETURNS INT DETERMINISTIC NO SQL SQL SECURITY INVOKER
BEGIN
 RETURN (GREATEST(0,TIMESTAMPDIFF(SECOND,p_due,p_reference)) + 86399) DIV 86400;
END$$

CREATE PROCEDURE sp_borrow(IN p_user INT, IN p_copy INT)
SQL SECURITY DEFINER
BEGIN
 DECLARE v_reader INT;
 DECLARE v_book INT;
 DECLARE v_book_active BOOLEAN;
 DECLARE v_copy_status VARCHAR(20);
 DECLARE v_active_loan INT;
 DECLARE v_max, v_days, v_count INT;
 DECLARE v_hold, v_hold_user INT;
 DECLARE v_loan INT;
 DECLARE v_now DATETIME;
 DECLARE EXIT HANDLER FOR SQLEXCEPTION BEGIN ROLLBACK; RESIGNAL; END;

 START TRANSACTION;
 SELECT id INTO v_reader FROM users WHERE id=p_user AND role='reader' AND is_active FOR UPDATE;
 IF v_reader IS NULL THEN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='reader_unavailable';
 END IF;
 SELECT book_id INTO v_book FROM book_copies WHERE id=p_copy;
 SELECT is_active INTO v_book_active FROM books WHERE id=v_book FOR UPDATE;
 SELECT inventory_status INTO v_copy_status FROM book_copies WHERE id=p_copy FOR UPDATE;
 IF v_copy_status IS NULL THEN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='copy_missing';
 END IF;
 IF NOT v_book_active OR v_copy_status <> 'circulating' THEN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='copy_unavailable';
 END IF;
 SELECT id INTO v_active_loan FROM loans WHERE active_copy_id=p_copy FOR UPDATE;
 IF v_active_loan IS NOT NULL THEN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='copy_already_borrowed';
 END IF;
 SELECT max_books, loan_days INTO v_max, v_days FROM borrowing_rules WHERE id=1 FOR SHARE;
 SELECT COUNT(*) INTO v_count FROM loans WHERE user_id=p_user AND returned_at IS NULL FOR UPDATE;
 IF v_count >= v_max THEN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='borrow_limit';
 END IF;
 SELECT id,user_id INTO v_hold,v_hold_user FROM reservations
  WHERE book_id=v_book AND status='waiting' ORDER BY id LIMIT 1 FOR UPDATE;
 IF v_hold IS NOT NULL AND v_hold_user<>p_user THEN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='reserved_for_other';
 END IF;
 SET v_now=CURRENT_TIMESTAMP;
 INSERT INTO loans(user_id,copy_id,borrowed_at,due_at)
 VALUES(p_user,p_copy,v_now,TIMESTAMPADD(DAY,v_days,v_now));
 SET v_loan=LAST_INSERT_ID();
 IF v_hold IS NOT NULL THEN
  UPDATE reservations SET status='fulfilled',closed_at=v_now WHERE id=v_hold;
 END IF;
 COMMIT;
 SELECT v_loan AS id;
END$$

CREATE PROCEDURE sp_return(IN p_loan INT)
SQL SECURITY DEFINER
BEGIN
 DECLARE v_user,v_copy,v_book,v_lock INT;
 DECLARE EXIT HANDLER FOR SQLEXCEPTION BEGIN ROLLBACK; RESIGNAL; END;

 START TRANSACTION;
 SELECT user_id,copy_id INTO v_user,v_copy FROM loans WHERE id=p_loan;
 IF v_user IS NULL THEN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='loan_missing';
 END IF;
 SELECT id INTO v_lock FROM users WHERE id=v_user FOR UPDATE;
 SELECT book_id INTO v_book FROM book_copies WHERE id=v_copy;
 SELECT id INTO v_lock FROM books WHERE id=v_book FOR UPDATE;
 SELECT id INTO v_lock FROM book_copies WHERE id=v_copy FOR UPDATE;
 UPDATE loans SET returned_at=CURRENT_TIMESTAMP WHERE id=p_loan AND returned_at IS NULL;
 IF ROW_COUNT()=0 THEN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='already_returned';
 END IF;
 COMMIT;
 SELECT 'returned' AS status;
END$$

CREATE PROCEDURE sp_renew(IN p_loan INT, IN p_actor INT, IN p_admin BOOLEAN)
SQL SECURITY DEFINER
BEGIN
 DECLARE v_user,v_copy,v_book,v_renewals,v_max,v_days,v_other INT;
 DECLARE v_reader_active,v_book_active BOOLEAN;
 DECLARE v_copy_status VARCHAR(20);
 DECLARE v_due,v_returned DATETIME;
 DECLARE EXIT HANDLER FOR SQLEXCEPTION BEGIN ROLLBACK; RESIGNAL; END;

 START TRANSACTION;
 SELECT user_id,copy_id INTO v_user,v_copy FROM loans WHERE id=p_loan;
 IF v_user IS NULL OR (NOT p_admin AND v_user<>p_actor) THEN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='loan_missing';
 END IF;
 SELECT is_active INTO v_reader_active FROM users WHERE id=v_user FOR UPDATE;
 SELECT book_id INTO v_book FROM book_copies WHERE id=v_copy;
 SELECT is_active INTO v_book_active FROM books WHERE id=v_book FOR UPDATE;
 SELECT inventory_status INTO v_copy_status FROM book_copies WHERE id=v_copy FOR UPDATE;
 SELECT due_at,returned_at,renewal_count INTO v_due,v_returned,v_renewals
  FROM loans WHERE id=p_loan FOR UPDATE;
 IF v_returned IS NOT NULL OR v_due < CURRENT_TIMESTAMP OR NOT v_reader_active
  OR NOT v_book_active OR v_copy_status <> 'circulating' THEN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='renew_unavailable';
 END IF;
 SELECT max_renewals,loan_days INTO v_max,v_days FROM borrowing_rules WHERE id=1 FOR SHARE;
 IF v_renewals>=v_max THEN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='renew_limit';
 END IF;
 SELECT id INTO v_other FROM reservations WHERE book_id=v_book AND status='waiting'
  AND user_id<>v_user ORDER BY id LIMIT 1 FOR UPDATE;
 IF v_other IS NOT NULL THEN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='reserved_for_other';
 END IF;
 SET v_due=TIMESTAMPADD(DAY,v_days,v_due);
 UPDATE loans SET due_at=v_due,renewal_count=v_renewals+1 WHERE id=p_loan;
 COMMIT;
 SELECT v_due AS due_at,v_renewals+1 AS renewal_count;
END$$

CREATE PROCEDURE sp_reserve(IN p_book INT, IN p_user INT)
SQL SECURITY DEFINER
BEGIN
 DECLARE v_reader,v_book,v_copy,v_existing,v_id INT;
 DECLARE EXIT HANDLER FOR SQLEXCEPTION BEGIN ROLLBACK; RESIGNAL; END;

 START TRANSACTION;
 SELECT id INTO v_reader FROM users WHERE id=p_user AND role='reader' AND is_active FOR UPDATE;
 IF v_reader IS NULL THEN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='reader_unavailable';
 END IF;
 SELECT id INTO v_book FROM books WHERE id=p_book AND is_active FOR UPDATE;
 SELECT id INTO v_copy FROM book_copies WHERE book_id=p_book AND inventory_status='circulating'
  ORDER BY id LIMIT 1 FOR UPDATE;
 IF v_book IS NULL OR v_copy IS NULL THEN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='reservation_unavailable';
 END IF;
 SELECT id INTO v_existing FROM reservations
  WHERE book_id=p_book AND user_id=p_user AND waiting_slot=1 FOR UPDATE;
 IF v_existing IS NOT NULL THEN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='reservation_exists';
 END IF;
 INSERT INTO reservations(user_id,book_id) VALUES(p_user,p_book);
 SET v_id=LAST_INSERT_ID();
 COMMIT;
 SELECT v_id AS id;
END$$

CREATE PROCEDURE sp_cancel_reservation(IN p_id INT, IN p_actor INT, IN p_admin BOOLEAN)
SQL SECURITY DEFINER
BEGIN
 DECLARE v_user,v_book,v_lock INT;
 DECLARE EXIT HANDLER FOR SQLEXCEPTION BEGIN ROLLBACK; RESIGNAL; END;

 START TRANSACTION;
 SELECT user_id,book_id INTO v_user,v_book FROM reservations WHERE id=p_id;
 IF v_user IS NULL OR (NOT p_admin AND v_user<>p_actor) THEN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='reservation_missing';
 END IF;
 SELECT id INTO v_lock FROM users WHERE id=v_user FOR UPDATE;
 SELECT id INTO v_lock FROM books WHERE id=v_book FOR UPDATE;
 UPDATE reservations SET status='cancelled',closed_at=CURRENT_TIMESTAMP WHERE id=p_id AND status='waiting';
 IF ROW_COUNT()=0 THEN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='reservation_closed';
 END IF;
 COMMIT;
 SELECT 'cancelled' AS status;
END$$

DELIMITER ;

CREATE SQL SECURITY DEFINER VIEW v_loan_details AS
 SELECT l.id,l.user_id,c.book_id,l.copy_id,u.name AS reader,c.barcode,b.title,
 l.borrowed_at,l.due_at,l.returned_at,l.renewal_count,
 CASE WHEN l.returned_at IS NOT NULL THEN 'returned'
      WHEN l.due_at < CURRENT_TIMESTAMP THEN 'overdue' ELSE 'borrowed' END AS status,
 fn_overdue_days(l.due_at,COALESCE(l.returned_at,CURRENT_TIMESTAMP)) AS overdue_days
 FROM loans l JOIN users u ON u.id=l.user_id
 JOIN book_copies c ON c.id=l.copy_id JOIN books b ON b.id=c.book_id;

CREATE OR REPLACE SQL SECURITY DEFINER VIEW v_current_loans AS
 SELECT id,user_id,reader,barcode,title,borrowed_at,due_at,returned_at,status,overdue_days,book_id,copy_id,renewal_count
 FROM v_loan_details WHERE returned_at IS NULL;

CREATE SQL SECURITY DEFINER VIEW v_copy_status AS
 SELECT c.id,c.book_id,c.barcode,c.location,c.inventory_status,b.title,
 CASE WHEN c.inventory_status<>'circulating' THEN c.inventory_status
      WHEN l.id IS NOT NULL THEN 'borrowed' WHEN NOT b.is_active THEN 'inactive' ELSE 'available' END AS status,
 l.id AS active_loan_id,b.is_active AS book_active
 FROM book_copies c JOIN books b ON c.book_id=b.id
 LEFT JOIN loans l ON l.active_copy_id=c.id;
