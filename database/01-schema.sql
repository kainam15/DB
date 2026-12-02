SET NAMES utf8mb4;
CREATE DATABASE IF NOT EXISTS library CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
USE library;
CREATE TABLE users (
 id INT AUTO_INCREMENT PRIMARY KEY,
 username VARCHAR(60) NOT NULL UNIQUE,
 name VARCHAR(80) NOT NULL,
 password_hash VARCHAR(255) NOT NULL,
 role ENUM('admin','reader') NOT NULL
);
CREATE TABLE categories (
 id INT AUTO_INCREMENT PRIMARY KEY,
 name VARCHAR(80) NOT NULL UNIQUE
);
CREATE TABLE books (
 id INT AUTO_INCREMENT PRIMARY KEY,
 isbn VARCHAR(20) NOT NULL UNIQUE,
 title VARCHAR(200) NOT NULL,
 author VARCHAR(120) NOT NULL,
 publisher VARCHAR(120) NOT NULL DEFAULT '',
 category_id INT NOT NULL,
 FOREIGN KEY (category_id) REFERENCES categories(id),
 INDEX idx_title(title), INDEX idx_author(author)
);
CREATE TABLE book_copies (
 id INT AUTO_INCREMENT PRIMARY KEY,
 book_id INT NOT NULL,
 barcode VARCHAR(50) NOT NULL UNIQUE,
 location VARCHAR(100) NOT NULL,
 FOREIGN KEY (book_id) REFERENCES books(id)
);
CREATE TABLE borrowing_rules (
 id INT PRIMARY KEY CHECK (id=1),
 max_books INT NOT NULL CHECK (max_books>0),
 loan_days INT NOT NULL CHECK (loan_days>0)
);
CREATE TABLE loans (
 id INT AUTO_INCREMENT PRIMARY KEY,
 user_id INT NOT NULL,
 copy_id INT NOT NULL,
 borrowed_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
 due_at DATETIME NOT NULL,
 returned_at DATETIME NULL,
 active_copy_id INT GENERATED ALWAYS AS (CASE WHEN returned_at IS NULL THEN copy_id ELSE NULL END) STORED,
 UNIQUE KEY uq_active_copy(active_copy_id),
 FOREIGN KEY (user_id) REFERENCES users(id),
 FOREIGN KEY (copy_id) REFERENCES book_copies(id),
 INDEX idx_user_return(user_id,returned_at),
 CHECK (due_at >= borrowed_at),
 CHECK (returned_at IS NULL OR returned_at >= borrowed_at)
);
CREATE VIEW v_current_loans AS
 SELECT l.id, l.user_id, u.name AS reader, c.barcode, b.title,
 l.borrowed_at,l.due_at,l.returned_at,
 CASE WHEN l.due_at < CURRENT_TIMESTAMP THEN 'overdue' ELSE 'borrowed' END AS status
 FROM loans l JOIN users u ON u.id=l.user_id
 JOIN book_copies c ON c.id=l.copy_id JOIN books b ON b.id=c.book_id
 WHERE l.returned_at IS NULL;
