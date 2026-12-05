SET NAMES utf8mb4;

CREATE TABLE `reservations` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `book_id` int NOT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `closed_at` datetime DEFAULT NULL,
  `status` enum('waiting','fulfilled','cancelled') NOT NULL DEFAULT 'waiting',
  `waiting_slot` tinyint GENERATED ALWAYS AS ((case when (`status` = _utf8mb4'waiting') then 1 end)) STORED,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_reservation_waiting` (`user_id`,`book_id`,`waiting_slot`),
  KEY `idx_reservation_queue` (`book_id`,`status`,`id`),
  CONSTRAINT `reservations_ibfk_1` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`),
  CONSTRAINT `reservations_ibfk_2` FOREIGN KEY (`book_id`) REFERENCES `books` (`id`),
  CONSTRAINT `chk_reservation_closed` CHECK ((((`status` = _utf8mb4'waiting') and (`closed_at` is null)) or ((`status` in (_utf8mb4'fulfilled',_utf8mb4'cancelled')) and (`closed_at` is not null) and (`closed_at` >= `created_at`))))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
