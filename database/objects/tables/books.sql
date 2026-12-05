SET NAMES utf8mb4;

CREATE TABLE `books` (
  `id` int NOT NULL AUTO_INCREMENT,
  `isbn` varchar(20) NOT NULL,
  `title` varchar(200) NOT NULL,
  `author` varchar(120) NOT NULL,
  `publisher` varchar(120) NOT NULL DEFAULT '',
  `category_id` int NOT NULL,
  `is_active` tinyint(1) NOT NULL DEFAULT '1',
  PRIMARY KEY (`id`),
  UNIQUE KEY `isbn` (`isbn`),
  KEY `category_id` (`category_id`),
  KEY `idx_title` (`title`),
  KEY `idx_author` (`author`),
  FULLTEXT KEY `ft_books_title_author` (`title`,`author`) /*!50100 WITH PARSER `ngram` */ ,
  CONSTRAINT `books_ibfk_1` FOREIGN KEY (`category_id`) REFERENCES `categories` (`id`),
  CONSTRAINT `chk_books_active` CHECK ((`is_active` in (0,1))),
  CONSTRAINT `chk_books_required` CHECK ((regexp_like(`isbn`,_utf8mb4'[^[:space:]]') and regexp_like(`title`,_utf8mb4'[^[:space:]]') and regexp_like(`author`,_utf8mb4'[^[:space:]]')))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
