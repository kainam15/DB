SET NAMES utf8mb4;

DELIMITER $$

CREATE TRIGGER audit_categories_update AFTER UPDATE ON categories FOR EACH ROW
BEGIN
    CALL sp_log_change('categories',NEW.id,'update',
     JSON_OBJECT('name',OLD.name),
     JSON_OBJECT('name',NEW.name));
END$$

DELIMITER ;
