SET NAMES utf8mb4;

DELIMITER $$

CREATE TRIGGER audit_users_delete AFTER DELETE ON users FOR EACH ROW
BEGIN
    CALL sp_log_change('users',OLD.id,'delete',
     JSON_OBJECT('username',OLD.username, 'name',OLD.name, 'role',OLD.role,
      'is_active',OLD.is_active),
     NULL);
END$$

DELIMITER ;
