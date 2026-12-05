SET NAMES utf8mb4;

DELIMITER $$

CREATE TRIGGER audit_users_update AFTER UPDATE ON users FOR EACH ROW
BEGIN
    CALL sp_log_change('users',NEW.id,'update',
     JSON_OBJECT('username',OLD.username, 'name',OLD.name, 'role',OLD.role,
      'is_active',OLD.is_active),
     JSON_OBJECT('username',NEW.username, 'name',NEW.name, 'role',NEW.role,
      'is_active',NEW.is_active, 'credential_changed',NOT (OLD.password_hash <=> NEW.password_hash)));
END$$

DELIMITER ;
