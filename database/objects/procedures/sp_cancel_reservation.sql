SET NAMES utf8mb4;

DELIMITER $$

CREATE PROCEDURE sp_cancel_reservation(IN p_id INT, IN p_actor INT, IN p_admin BOOLEAN)
SQL SECURITY DEFINER
BEGIN
    DECLARE v_user, v_book, v_lock INT;
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    START TRANSACTION;

    -- 检查归属后锁读者和书目，再更新预约行。与借出兑现及书目停用共用书目锁。
    SELECT user_id, book_id INTO v_user, v_book
    FROM reservations
    WHERE id = p_id;
    IF v_user IS NULL OR (NOT p_admin AND v_user <> p_actor) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'reservation_missing';
    END IF;
    SELECT id INTO v_lock
    FROM users
    WHERE id = v_user
    FOR UPDATE;
    SELECT id INTO v_lock
    FROM books
    WHERE id = v_book
    FOR UPDATE;
    -- 仅允许 waiting 转为 cancelled，保留预约历史和关闭时间。
    UPDATE reservations
    SET status = 'cancelled', closed_at = CURRENT_TIMESTAMP
    WHERE id = p_id AND status = 'waiting';
    IF ROW_COUNT() = 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'reservation_closed';
    END IF;
    COMMIT;
    SELECT 'cancelled' AS status;
END$$

DELIMITER ;
