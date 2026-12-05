SET NAMES utf8mb4;

DELIMITER $$

CREATE TRIGGER audit_categories_delete AFTER DELETE ON categories FOR EACH ROW
BEGIN
    CALL sp_log_change('categories',OLD.id,'delete',
     JSON_OBJECT('name',OLD.name),
     NULL);
END$$

DELIMITER ;
