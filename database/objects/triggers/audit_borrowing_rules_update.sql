SET NAMES utf8mb4;

DELIMITER $$

CREATE TRIGGER audit_borrowing_rules_update AFTER UPDATE ON borrowing_rules FOR EACH ROW
BEGIN
    CALL sp_log_change('borrowing_rules',NEW.id,'update',
     JSON_OBJECT('max_books',OLD.max_books, 'loan_days',OLD.loan_days, 'max_renewals',OLD.max_renewals),
     JSON_OBJECT('max_books',NEW.max_books, 'loan_days',NEW.loan_days, 'max_renewals',NEW.max_renewals));
END$$

DELIMITER ;
