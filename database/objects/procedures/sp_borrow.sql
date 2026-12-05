SET NAMES utf8mb4;

DELIMITER $$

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
    -- 任何 SQL 异常均回滚本次借出；SIGNAL 的业务错误也会继续传给 Python。
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    START TRANSACTION;

    -- 先锁读者，再查单册所属书目并按书目 → 单册加锁。读者锁串行化同一人的额度检查。
    SELECT id INTO v_reader
    FROM users
    WHERE id = p_user AND role = 'reader' AND is_active
    FOR UPDATE;
    IF v_reader IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'reader_unavailable';
    END IF;
    SELECT book_id INTO v_book
    FROM book_copies
    WHERE id = p_copy;
    SELECT is_active INTO v_book_active
    FROM books
    WHERE id = v_book
    FOR UPDATE;
    SELECT inventory_status INTO v_copy_status
    FROM book_copies
    WHERE id = p_copy
    FOR UPDATE;
    IF v_copy_status IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'copy_missing';
    END IF;
    IF NOT v_book_active OR v_copy_status <> 'circulating' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'copy_unavailable';
    END IF;

    -- 检查当前借阅和规则。生成列 active_copy_id 的唯一索引约束同一单册的未归还记录。
    SELECT id INTO v_active_loan
    FROM loans
    WHERE active_copy_id = p_copy
    FOR UPDATE;
    IF v_active_loan IS NOT NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'copy_already_borrowed';
    END IF;
    SELECT max_books, loan_days INTO v_max, v_days
    FROM borrowing_rules
    WHERE id = 1
    FOR SHARE;
    SELECT COUNT(*) INTO v_count
    FROM loans
    WHERE user_id = p_user AND returned_at IS NULL
    FOR UPDATE;
    IF v_count >= v_max THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'borrow_limit';
    END IF;

    -- 按 id 读取先到的待处理预约。借出、兑现预约及触发器写入的审计记录一起提交。
    SELECT id, user_id INTO v_hold, v_hold_user
    FROM reservations
    WHERE book_id = v_book AND status = 'waiting'
    ORDER BY id
    LIMIT 1
    FOR UPDATE;
    IF v_hold IS NOT NULL AND v_hold_user <> p_user THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'reserved_for_other';
    END IF;
    -- 以数据库当前时间计算应还时间，插入借阅历史而不是修改馆藏为借出。
    SET v_now = CURRENT_TIMESTAMP;
    INSERT INTO loans (user_id, copy_id, borrowed_at, due_at)
    VALUES (p_user, p_copy, v_now, TIMESTAMPADD(DAY, v_days, v_now));
    SET v_loan = LAST_INSERT_ID();
    IF v_hold IS NOT NULL THEN
        UPDATE reservations
        SET status = 'fulfilled', closed_at = v_now
        WHERE id = v_hold;
    END IF;
    COMMIT;
    SELECT v_loan AS id;
END$$

DELIMITER ;
