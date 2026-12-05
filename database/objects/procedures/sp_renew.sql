SET NAMES utf8mb4;

DELIMITER $$

CREATE PROCEDURE sp_renew(IN p_loan INT, IN p_actor INT, IN p_admin BOOLEAN)
SQL SECURITY DEFINER
BEGIN
    DECLARE v_user, v_copy, v_book, v_renewals, v_max, v_days, v_other INT;
    DECLARE v_reader_active, v_book_active BOOLEAN;
    DECLARE v_copy_status VARCHAR(20);
    DECLARE v_due, v_returned DATETIME;
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    START TRANSACTION;

    -- 读者只能续借自己的记录。先定位记录，再按读者 → 书目 → 单册 → 借阅顺序加锁。
    SELECT user_id, copy_id INTO v_user, v_copy
    FROM loans
    WHERE id = p_loan;
    IF v_user IS NULL OR (NOT p_admin AND v_user <> p_actor) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'loan_missing';
    END IF;
    SELECT is_active INTO v_reader_active
    FROM users
    WHERE id = v_user
    FOR UPDATE;
    SELECT book_id INTO v_book
    FROM book_copies
    WHERE id = v_copy;
    SELECT is_active INTO v_book_active
    FROM books
    WHERE id = v_book
    FOR UPDATE;
    SELECT inventory_status INTO v_copy_status
    FROM book_copies
    WHERE id = v_copy
    FOR UPDATE;
    SELECT due_at, returned_at, renewal_count INTO v_due, v_returned, v_renewals
    FROM loans
    WHERE id = p_loan
    FOR UPDATE;
    -- 已归还、已逾期、读者停用、书目停用或单册不可流通时拒绝续借。
    IF v_returned IS NOT NULL OR v_due < CURRENT_TIMESTAMP OR NOT v_reader_active
       OR NOT v_book_active OR v_copy_status <> 'circulating' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'renew_unavailable';
    END IF;

    -- 读取当前续借规则。如其他读者仍在排队，保留其预约优先权。
    SELECT max_renewals, loan_days INTO v_max, v_days
    FROM borrowing_rules
    WHERE id = 1
    FOR SHARE;
    IF v_renewals >= v_max THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'renew_limit';
    END IF;
    SELECT id INTO v_other
    FROM reservations
    WHERE book_id = v_book AND status = 'waiting' AND user_id <> v_user
    ORDER BY id
    LIMIT 1
    FOR UPDATE;
    IF v_other IS NOT NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'reserved_for_other';
    END IF;

    -- 从原应还时间延长期限。
    SET v_due = TIMESTAMPADD(DAY, v_days, v_due);
    UPDATE loans
    SET due_at = v_due, renewal_count = v_renewals + 1
    WHERE id = p_loan;
    COMMIT;
    SELECT v_due AS due_at, v_renewals + 1 AS renewal_count;
END$$

DELIMITER ;
