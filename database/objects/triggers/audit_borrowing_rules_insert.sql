SET NAMES utf8mb4;

DELIMITER $$

CREATE TRIGGER audit_borrowing_rules_insert AFTER INSERT ON borrowing_rules FOR EACH ROW
BEGIN
    CALL sp_log_change('borrowing_rules',NEW.id,'insert',
     NULL,
     JSON_OBJECT('max_books',NEW.max_books, 'loan_days',NEW.loan_days, 'max_renewals',NEW.max_renewals));
END$$

DELIMITER ;
