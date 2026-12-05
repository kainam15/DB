SET NAMES utf8mb4;

DELIMITER $$

CREATE TRIGGER audit_book_copies_delete AFTER DELETE ON book_copies FOR EACH ROW
BEGIN
    CALL sp_log_change('book_copies',OLD.id,'delete',
     JSON_OBJECT('book_id',OLD.book_id, 'barcode',OLD.barcode, 'location',OLD.location,
      'inventory_status',OLD.inventory_status),
     NULL);
END$$

DELIMITER ;
