SET NAMES utf8mb4;

DELIMITER $$

CREATE TRIGGER audit_loans_update AFTER UPDATE ON loans FOR EACH ROW
BEGIN
    CALL sp_log_change('loans',NEW.id,'update',
     JSON_OBJECT('user_id',OLD.user_id, 'copy_id',OLD.copy_id, 'borrowed_at',OLD.borrowed_at,
      'due_at',OLD.due_at, 'returned_at',OLD.returned_at, 'renewal_count',OLD.renewal_count),
     JSON_OBJECT('user_id',NEW.user_id, 'copy_id',NEW.copy_id, 'borrowed_at',NEW.borrowed_at,
      'due_at',NEW.due_at, 'returned_at',NEW.returned_at, 'renewal_count',NEW.renewal_count));
END$$

DELIMITER ;
