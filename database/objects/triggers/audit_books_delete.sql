SET NAMES utf8mb4;

DELIMITER $$

CREATE TRIGGER audit_books_delete AFTER DELETE ON books FOR EACH ROW
BEGIN
    CALL sp_log_change('books',OLD.id,'delete',
     JSON_OBJECT('isbn',OLD.isbn, 'title',OLD.title, 'author',OLD.author,
      'publisher',OLD.publisher, 'category_id',OLD.category_id, 'is_active',OLD.is_active),
     NULL);
END$$

DELIMITER ;
