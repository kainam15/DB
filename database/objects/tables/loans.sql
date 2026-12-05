SET NAMES utf8mb4;

CREATE TABLE `loans` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `copy_id` int NOT NULL,
  `borrowed_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `due_at` datetime NOT NULL,
  `returned_at` datetime DEFAULT NULL,
  `active_copy_id` int GENERATED ALWAYS AS ((case when (`returned_at` is null) then `copy_id` else NULL end)) STORED,
  `renewal_count` int NOT NULL DEFAULT '0',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_active_copy` (`active_copy_id`),
  KEY `copy_id` (`copy_id`),
  KEY `idx_user_return` (`user_id`,`returned_at`),
  KEY `idx_loans_borrowed_at` (`borrowed_at`),
  CONSTRAINT `loans_ibfk_1` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`),
  CONSTRAINT `loans_ibfk_2` FOREIGN KEY (`copy_id`) REFERENCES `book_copies` (`id`),
  CONSTRAINT `chk_loans_renewals` CHECK ((`renewal_count` between 0 and 10)),
  CONSTRAINT `loans_chk_1` CHECK ((`due_at` >= `borrowed_at`)),
  CONSTRAINT `loans_chk_2` CHECK (((`returned_at` is null) or (`returned_at` >= `borrowed_at`)))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
