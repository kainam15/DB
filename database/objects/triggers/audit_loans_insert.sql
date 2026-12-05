SET NAMES utf8mb4;

DELIMITER $$

CREATE TRIGGER audit_loans_insert AFTER INSERT ON loans FOR EACH ROW
BEGIN
    CALL sp_log_change('loans',NEW.id,'insert',
     NULL,
     JSON_OBJECT('user_id',NEW.user_id, 'copy_id',NEW.copy_id, 'borrowed_at',NEW.borrowed_at,
      'due_at',NEW.due_at, 'returned_at',NEW.returned_at, 'renewal_count',NEW.renewal_count));
END$$

DELIMITER ;
