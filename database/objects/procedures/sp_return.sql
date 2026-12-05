SET NAMES utf8mb4;

DELIMITER $$

CREATE PROCEDURE sp_return(IN p_loan INT)
SQL SECURITY DEFINER
BEGIN
    DECLARE v_user, v_copy, v_book, v_lock INT;
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    START TRANSACTION;

    -- 先定位引用关系，再与借出保持相同的读者 → 书目 → 单册加锁顺序。
    SELECT user_id, copy_id INTO v_user, v_copy
    FROM loans
    WHERE id = p_loan;
    IF v_user IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'loan_missing';
    END IF;
    SELECT id INTO v_lock
    FROM users
    WHERE id = v_user
    FOR UPDATE;
    SELECT book_id INTO v_book
    FROM book_copies
    WHERE id = v_copy;
    SELECT id INTO v_lock
    FROM books
    WHERE id = v_book
    FOR UPDATE;
    SELECT id INTO v_lock
    FROM book_copies
    WHERE id = v_copy
    FOR UPDATE;

    -- 条件更新只允许未归还的记录变更一次。成功归还后生成列自动释放单册的借阅占位。
    UPDATE loans
    SET returned_at = CURRENT_TIMESTAMP
    WHERE id = p_loan AND returned_at IS NULL;
    IF ROW_COUNT() = 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'already_returned';
    END IF;
    COMMIT;
    SELECT 'returned' AS status;
END$$

DELIMITER ;
