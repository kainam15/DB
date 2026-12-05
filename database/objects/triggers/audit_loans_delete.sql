SET NAMES utf8mb4;

DELIMITER $$

CREATE TRIGGER audit_loans_delete AFTER DELETE ON loans FOR EACH ROW
BEGIN
    CALL sp_log_change('loans',OLD.id,'delete',
     JSON_OBJECT('user_id',OLD.user_id, 'copy_id',OLD.copy_id, 'borrowed_at',OLD.borrowed_at,
      'due_at',OLD.due_at, 'returned_at',OLD.returned_at, 'renewal_count',OLD.renewal_count),
     NULL);
END$$

DELIMITER ;
