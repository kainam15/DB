SET NAMES utf8mb4;

CREATE TABLE `book_copies` (
  `id` int NOT NULL AUTO_INCREMENT,
  `book_id` int NOT NULL,
  `barcode` varchar(50) NOT NULL,
  `location` varchar(100) NOT NULL,
  `inventory_status` enum('circulating','lost','retired') NOT NULL DEFAULT 'circulating',
  PRIMARY KEY (`id`),
  UNIQUE KEY `barcode` (`barcode`),
  KEY `book_id` (`book_id`),
  CONSTRAINT `book_copies_ibfk_1` FOREIGN KEY (`book_id`) REFERENCES `books` (`id`),
  CONSTRAINT `chk_copies_required` CHECK ((regexp_like(`barcode`,_utf8mb4'[^[:space:]]') and regexp_like(`location`,_utf8mb4'[^[:space:]]')))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
