SET NAMES utf8mb4;

DELIMITER $$

CREATE PROCEDURE sp_log_change(
    IN p_table VARCHAR(32), IN p_id INT, IN p_action VARCHAR(6), IN p_before JSON, IN p_after JSON
)
SQL SECURITY DEFINER
BEGIN
    -- 继承调用触发器的事务，业务写入回滚时审计同步回滚。
    INSERT INTO audit_logs (table_name, row_id, action, actor_id, db_account, before_data, after_data)
    VALUES (p_table, p_id, p_action, @library_actor_id, USER(), p_before, p_after);
END$$

DELIMITER ;
