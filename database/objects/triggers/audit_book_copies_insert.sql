SET NAMES utf8mb4;

DELIMITER $$

CREATE TRIGGER audit_book_copies_insert AFTER INSERT ON book_copies FOR EACH ROW
BEGIN
    CALL sp_log_change('book_copies',NEW.id,'insert',
     NULL,
     JSON_OBJECT('book_id',NEW.book_id, 'barcode',NEW.barcode, 'location',NEW.location,
      'inventory_status',NEW.inventory_status));
END$$

DELIMITER ;
