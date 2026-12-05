SET NAMES utf8mb4;

DELIMITER $$

CREATE TRIGGER audit_borrowing_rules_delete AFTER DELETE ON borrowing_rules FOR EACH ROW
BEGIN
    CALL sp_log_change('borrowing_rules',OLD.id,'delete',
     JSON_OBJECT('max_books',OLD.max_books, 'loan_days',OLD.loan_days, 'max_renewals',OLD.max_renewals),
     NULL);
END$$

DELIMITER ;
