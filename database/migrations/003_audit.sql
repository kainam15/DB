SET NAMES utf8mb4;

CREATE TABLE audit_logs (
 id BIGINT AUTO_INCREMENT PRIMARY KEY,
 changed_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
 table_name VARCHAR(32) NOT NULL,
 row_id INT NOT NULL,
 action ENUM('insert','update','delete') NOT NULL,
 actor_id INT NULL,
 db_account VARCHAR(288) NOT NULL,
 before_data JSON NULL,
 after_data JSON NULL,
 INDEX idx_audit_entity (table_name,row_id,id),
 INDEX idx_audit_actor (actor_id,id)
) ENGINE=InnoDB;

DELIMITER $$

CREATE PROCEDURE sp_log_change(
 IN p_table VARCHAR(32), IN p_id INT, IN p_action VARCHAR(6), IN p_before JSON, IN p_after JSON
)
SQL SECURITY DEFINER
BEGIN
 INSERT INTO audit_logs(table_name,row_id,action,actor_id,db_account,before_data,after_data)
 VALUES(p_table,p_id,p_action,@library_actor_id,USER(),p_before,p_after);
END$$

CREATE TRIGGER audit_users_insert AFTER INSERT ON users FOR EACH ROW
BEGIN
 CALL sp_log_change('users',NEW.id,'insert',
  NULL,
  JSON_OBJECT('username',NEW.username, 'name',NEW.name, 'role',NEW.role,
   'is_active',NEW.is_active));
END$$

CREATE TRIGGER audit_users_update AFTER UPDATE ON users FOR EACH ROW
BEGIN
 CALL sp_log_change('users',NEW.id,'update',
  JSON_OBJECT('username',OLD.username, 'name',OLD.name, 'role',OLD.role,
   'is_active',OLD.is_active),
  JSON_OBJECT('username',NEW.username, 'name',NEW.name, 'role',NEW.role,
   'is_active',NEW.is_active, 'credential_changed',NOT (OLD.password_hash <=> NEW.password_hash)));
END$$

CREATE TRIGGER audit_users_delete AFTER DELETE ON users FOR EACH ROW
BEGIN
 CALL sp_log_change('users',OLD.id,'delete',
  JSON_OBJECT('username',OLD.username, 'name',OLD.name, 'role',OLD.role,
   'is_active',OLD.is_active),
  NULL);
END$$

CREATE TRIGGER audit_categories_insert AFTER INSERT ON categories FOR EACH ROW
BEGIN
 CALL sp_log_change('categories',NEW.id,'insert',
  NULL,
  JSON_OBJECT('name',NEW.name));
END$$

CREATE TRIGGER audit_categories_update AFTER UPDATE ON categories FOR EACH ROW
BEGIN
 CALL sp_log_change('categories',NEW.id,'update',
  JSON_OBJECT('name',OLD.name),
  JSON_OBJECT('name',NEW.name));
END$$

CREATE TRIGGER audit_categories_delete AFTER DELETE ON categories FOR EACH ROW
BEGIN
 CALL sp_log_change('categories',OLD.id,'delete',
  JSON_OBJECT('name',OLD.name),
  NULL);
END$$

CREATE TRIGGER audit_books_insert AFTER INSERT ON books FOR EACH ROW
BEGIN
 CALL sp_log_change('books',NEW.id,'insert',
  NULL,
  JSON_OBJECT('isbn',NEW.isbn, 'title',NEW.title, 'author',NEW.author,
   'publisher',NEW.publisher, 'category_id',NEW.category_id, 'is_active',NEW.is_active));
END$$

CREATE TRIGGER audit_books_update AFTER UPDATE ON books FOR EACH ROW
BEGIN
 CALL sp_log_change('books',NEW.id,'update',
  JSON_OBJECT('isbn',OLD.isbn, 'title',OLD.title, 'author',OLD.author,
   'publisher',OLD.publisher, 'category_id',OLD.category_id, 'is_active',OLD.is_active),
  JSON_OBJECT('isbn',NEW.isbn, 'title',NEW.title, 'author',NEW.author,
   'publisher',NEW.publisher, 'category_id',NEW.category_id, 'is_active',NEW.is_active));
END$$

CREATE TRIGGER audit_books_delete AFTER DELETE ON books FOR EACH ROW
BEGIN
 CALL sp_log_change('books',OLD.id,'delete',
  JSON_OBJECT('isbn',OLD.isbn, 'title',OLD.title, 'author',OLD.author,
   'publisher',OLD.publisher, 'category_id',OLD.category_id, 'is_active',OLD.is_active),
  NULL);
END$$

CREATE TRIGGER audit_book_copies_insert AFTER INSERT ON book_copies FOR EACH ROW
BEGIN
 CALL sp_log_change('book_copies',NEW.id,'insert',
  NULL,
  JSON_OBJECT('book_id',NEW.book_id, 'barcode',NEW.barcode, 'location',NEW.location,
   'inventory_status',NEW.inventory_status));
END$$

CREATE TRIGGER audit_book_copies_update AFTER UPDATE ON book_copies FOR EACH ROW
BEGIN
 CALL sp_log_change('book_copies',NEW.id,'update',
  JSON_OBJECT('book_id',OLD.book_id, 'barcode',OLD.barcode, 'location',OLD.location,
   'inventory_status',OLD.inventory_status),
  JSON_OBJECT('book_id',NEW.book_id, 'barcode',NEW.barcode, 'location',NEW.location,
   'inventory_status',NEW.inventory_status));
END$$

CREATE TRIGGER audit_book_copies_delete AFTER DELETE ON book_copies FOR EACH ROW
BEGIN
 CALL sp_log_change('book_copies',OLD.id,'delete',
  JSON_OBJECT('book_id',OLD.book_id, 'barcode',OLD.barcode, 'location',OLD.location,
   'inventory_status',OLD.inventory_status),
  NULL);
END$$

CREATE TRIGGER audit_borrowing_rules_insert AFTER INSERT ON borrowing_rules FOR EACH ROW
BEGIN
 CALL sp_log_change('borrowing_rules',NEW.id,'insert',
  NULL,
  JSON_OBJECT('max_books',NEW.max_books, 'loan_days',NEW.loan_days, 'max_renewals',NEW.max_renewals));
END$$

CREATE TRIGGER audit_borrowing_rules_update AFTER UPDATE ON borrowing_rules FOR EACH ROW
BEGIN
 CALL sp_log_change('borrowing_rules',NEW.id,'update',
  JSON_OBJECT('max_books',OLD.max_books, 'loan_days',OLD.loan_days, 'max_renewals',OLD.max_renewals),
  JSON_OBJECT('max_books',NEW.max_books, 'loan_days',NEW.loan_days, 'max_renewals',NEW.max_renewals));
END$$

CREATE TRIGGER audit_borrowing_rules_delete AFTER DELETE ON borrowing_rules FOR EACH ROW
BEGIN
 CALL sp_log_change('borrowing_rules',OLD.id,'delete',
  JSON_OBJECT('max_books',OLD.max_books, 'loan_days',OLD.loan_days, 'max_renewals',OLD.max_renewals),
  NULL);
END$$

CREATE TRIGGER audit_loans_insert AFTER INSERT ON loans FOR EACH ROW
BEGIN
 CALL sp_log_change('loans',NEW.id,'insert',
  NULL,
  JSON_OBJECT('user_id',NEW.user_id, 'copy_id',NEW.copy_id, 'borrowed_at',NEW.borrowed_at,
   'due_at',NEW.due_at, 'returned_at',NEW.returned_at, 'renewal_count',NEW.renewal_count));
END$$

CREATE TRIGGER audit_loans_update AFTER UPDATE ON loans FOR EACH ROW
BEGIN
 CALL sp_log_change('loans',NEW.id,'update',
  JSON_OBJECT('user_id',OLD.user_id, 'copy_id',OLD.copy_id, 'borrowed_at',OLD.borrowed_at,
   'due_at',OLD.due_at, 'returned_at',OLD.returned_at, 'renewal_count',OLD.renewal_count),
  JSON_OBJECT('user_id',NEW.user_id, 'copy_id',NEW.copy_id, 'borrowed_at',NEW.borrowed_at,
   'due_at',NEW.due_at, 'returned_at',NEW.returned_at, 'renewal_count',NEW.renewal_count));
END$$

CREATE TRIGGER audit_loans_delete AFTER DELETE ON loans FOR EACH ROW
BEGIN
 CALL sp_log_change('loans',OLD.id,'delete',
  JSON_OBJECT('user_id',OLD.user_id, 'copy_id',OLD.copy_id, 'borrowed_at',OLD.borrowed_at,
   'due_at',OLD.due_at, 'returned_at',OLD.returned_at, 'renewal_count',OLD.renewal_count),
  NULL);
END$$

CREATE TRIGGER audit_reservations_insert AFTER INSERT ON reservations FOR EACH ROW
BEGIN
 CALL sp_log_change('reservations',NEW.id,'insert',
  NULL,
  JSON_OBJECT('user_id',NEW.user_id, 'book_id',NEW.book_id, 'created_at',NEW.created_at,
   'closed_at',NEW.closed_at, 'status',NEW.status));
END$$

CREATE TRIGGER audit_reservations_update AFTER UPDATE ON reservations FOR EACH ROW
BEGIN
 CALL sp_log_change('reservations',NEW.id,'update',
  JSON_OBJECT('user_id',OLD.user_id, 'book_id',OLD.book_id, 'created_at',OLD.created_at,
   'closed_at',OLD.closed_at, 'status',OLD.status),
  JSON_OBJECT('user_id',NEW.user_id, 'book_id',NEW.book_id, 'created_at',NEW.created_at,
   'closed_at',NEW.closed_at, 'status',NEW.status));
END$$

CREATE TRIGGER audit_reservations_delete AFTER DELETE ON reservations FOR EACH ROW
BEGIN
 CALL sp_log_change('reservations',OLD.id,'delete',
  JSON_OBJECT('user_id',OLD.user_id, 'book_id',OLD.book_id, 'created_at',OLD.created_at,
   'closed_at',OLD.closed_at, 'status',OLD.status),
  NULL);
END$$

DELIMITER ;
