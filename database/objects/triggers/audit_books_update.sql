SET NAMES utf8mb4;

DELIMITER $$

CREATE TRIGGER audit_books_update AFTER UPDATE ON books FOR EACH ROW
BEGIN
    CALL sp_log_change('books',NEW.id,'update',
     JSON_OBJECT('isbn',OLD.isbn, 'title',OLD.title, 'author',OLD.author,
      'publisher',OLD.publisher, 'category_id',OLD.category_id, 'is_active',OLD.is_active),
     JSON_OBJECT('isbn',NEW.isbn, 'title',NEW.title, 'author',NEW.author,
      'publisher',NEW.publisher, 'category_id',NEW.category_id, 'is_active',NEW.is_active));
END$$

DELIMITER ;
