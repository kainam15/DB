SET NAMES utf8mb4;

ALTER TABLE users
 ADD COLUMN is_active BOOLEAN NOT NULL DEFAULT TRUE,
 ADD COLUMN auth_version INT UNSIGNED NOT NULL DEFAULT 0,
 ALTER COLUMN role SET DEFAULT 'reader',
 ADD CONSTRAINT chk_users_active CHECK (is_active IN (0,1)),
 ADD CONSTRAINT chk_users_required CHECK (
   REGEXP_LIKE(username, '[^[:space:]]') AND REGEXP_LIKE(name, '[^[:space:]]'));

ALTER TABLE categories
 ADD CONSTRAINT chk_categories_name CHECK (REGEXP_LIKE(name, '[^[:space:]]'));

ALTER TABLE books
 ADD COLUMN is_active BOOLEAN NOT NULL DEFAULT TRUE,
 ADD CONSTRAINT chk_books_active CHECK (is_active IN (0,1)),
 ADD CONSTRAINT chk_books_required CHECK (
   REGEXP_LIKE(isbn, '[^[:space:]]') AND REGEXP_LIKE(title, '[^[:space:]]')
   AND REGEXP_LIKE(author, '[^[:space:]]'));

ALTER TABLE book_copies
 ADD COLUMN inventory_status ENUM('circulating','lost','retired') NOT NULL DEFAULT 'circulating',
 ADD CONSTRAINT chk_copies_required CHECK (
   REGEXP_LIKE(barcode, '[^[:space:]]') AND REGEXP_LIKE(location, '[^[:space:]]'));

ALTER TABLE borrowing_rules
 ADD COLUMN max_renewals INT NOT NULL DEFAULT 1,
 ADD CONSTRAINT chk_rules_books CHECK (max_books BETWEEN 1 AND 100),
 ADD CONSTRAINT chk_rules_days CHECK (loan_days BETWEEN 1 AND 365),
 ADD CONSTRAINT chk_rules_renewals CHECK (max_renewals BETWEEN 0 AND 10);

ALTER TABLE loans
 ADD COLUMN renewal_count INT NOT NULL DEFAULT 0,
 ADD CONSTRAINT chk_loans_renewals CHECK (renewal_count BETWEEN 0 AND 10),
 ADD INDEX idx_loans_borrowed_at (borrowed_at);

CREATE TABLE reservations (
 id INT AUTO_INCREMENT PRIMARY KEY,
 user_id INT NOT NULL,
 book_id INT NOT NULL,
 created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
 closed_at DATETIME NULL,
 status ENUM('waiting','fulfilled','cancelled') NOT NULL DEFAULT 'waiting',
 waiting_slot TINYINT GENERATED ALWAYS AS (CASE WHEN status='waiting' THEN 1 END) STORED,
 UNIQUE KEY uq_reservation_waiting (user_id,book_id,waiting_slot),
 INDEX idx_reservation_queue (book_id,status,id),
 FOREIGN KEY (user_id) REFERENCES users(id),
 FOREIGN KEY (book_id) REFERENCES books(id),
 CONSTRAINT chk_reservation_closed CHECK (
   (status='waiting' AND closed_at IS NULL) OR
   (status IN ('fulfilled','cancelled') AND closed_at IS NOT NULL AND closed_at>=created_at))
) ENGINE=InnoDB;
