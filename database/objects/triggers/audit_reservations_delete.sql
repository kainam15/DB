SET NAMES utf8mb4;

DELIMITER $$

CREATE TRIGGER audit_reservations_delete AFTER DELETE ON reservations FOR EACH ROW
BEGIN
    CALL sp_log_change('reservations',OLD.id,'delete',
     JSON_OBJECT('user_id',OLD.user_id, 'book_id',OLD.book_id, 'created_at',OLD.created_at,
      'closed_at',OLD.closed_at, 'status',OLD.status),
     NULL);
END$$

DELIMITER ;
