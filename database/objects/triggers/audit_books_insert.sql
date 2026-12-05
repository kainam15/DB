SET NAMES utf8mb4;

DELIMITER $$

CREATE TRIGGER audit_books_insert AFTER INSERT ON books FOR EACH ROW
BEGIN
    CALL sp_log_change('books',NEW.id,'insert',
     NULL,
     JSON_OBJECT('isbn',NEW.isbn, 'title',NEW.title, 'author',NEW.author,
      'publisher',NEW.publisher, 'category_id',NEW.category_id, 'is_active',NEW.is_active));
END$$

DELIMITER ;
