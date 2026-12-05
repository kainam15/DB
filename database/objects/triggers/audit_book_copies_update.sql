SET NAMES utf8mb4;

DELIMITER $$

CREATE TRIGGER audit_book_copies_update AFTER UPDATE ON book_copies FOR EACH ROW
BEGIN
    CALL sp_log_change('book_copies',NEW.id,'update',
     JSON_OBJECT('book_id',OLD.book_id, 'barcode',OLD.barcode, 'location',OLD.location,
      'inventory_status',OLD.inventory_status),
     JSON_OBJECT('book_id',NEW.book_id, 'barcode',NEW.barcode, 'location',NEW.location,
      'inventory_status',NEW.inventory_status));
END$$

DELIMITER ;
