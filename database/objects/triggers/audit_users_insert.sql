SET NAMES utf8mb4;

DELIMITER $$

CREATE TRIGGER audit_users_insert AFTER INSERT ON users FOR EACH ROW
BEGIN
    CALL sp_log_change('users',NEW.id,'insert',
     NULL,
     JSON_OBJECT('username',NEW.username, 'name',NEW.name, 'role',NEW.role,
      'is_active',NEW.is_active));
END$$

DELIMITER ;
