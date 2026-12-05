SET NAMES utf8mb4;

DELIMITER $$

CREATE TRIGGER audit_reservations_insert AFTER INSERT ON reservations FOR EACH ROW
BEGIN
    CALL sp_log_change('reservations',NEW.id,'insert',
     NULL,
     JSON_OBJECT('user_id',NEW.user_id, 'book_id',NEW.book_id, 'created_at',NEW.created_at,
      'closed_at',NEW.closed_at, 'status',NEW.status));
END$$

DELIMITER ;
