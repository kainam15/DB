SET NAMES utf8mb4;

DELIMITER $$

CREATE TRIGGER audit_categories_insert AFTER INSERT ON categories FOR EACH ROW
BEGIN
    CALL sp_log_change('categories',NEW.id,'insert',
     NULL,
     JSON_OBJECT('name',NEW.name));
END$$

DELIMITER ;
