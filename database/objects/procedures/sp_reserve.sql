SET NAMES utf8mb4;

DELIMITER $$

CREATE PROCEDURE sp_reserve(IN p_book INT, IN p_user INT)
SQL SECURITY DEFINER
BEGIN
    DECLARE v_reader, v_book, v_copy, v_existing, v_id INT;
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    START TRANSACTION;

    -- 依次锁活跃读者、上架书目和一个可流通单册。单册当前借出时也允许预约。
    SELECT id INTO v_reader
    FROM users
    WHERE id = p_user AND role = 'reader' AND is_active
    FOR UPDATE;
    IF v_reader IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'reader_unavailable';
    END IF;
    SELECT id INTO v_book
    FROM books
    WHERE id = p_book AND is_active
    FOR UPDATE;
    SELECT id INTO v_copy
    FROM book_copies
    WHERE book_id = p_book AND inventory_status = 'circulating'
    ORDER BY id
    LIMIT 1
    FOR UPDATE;
    IF v_book IS NULL OR v_copy IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'reservation_unavailable';
    END IF;

    -- waiting_slot 只为待处理记录占位。同一读者在同一书目只能排队一次。
    SELECT id INTO v_existing
    FROM reservations
    WHERE book_id = p_book AND user_id = p_user AND waiting_slot = 1
    FOR UPDATE;
    IF v_existing IS NOT NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'reservation_exists';
    END IF;
    -- 插入一条待处理预约；排队顺序使用预约编号，不提前占用某一本单册。
    INSERT INTO reservations (user_id, book_id)
    VALUES (p_user, p_book);
    SET v_id = LAST_INSERT_ID();
    COMMIT;
    SELECT v_id AS id;
END$$

DELIMITER ;
