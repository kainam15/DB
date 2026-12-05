SET NAMES utf8mb4;

CREATE TABLE `audit_logs` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `changed_at` datetime(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  `table_name` varchar(32) NOT NULL,
  `row_id` int NOT NULL,
  `action` enum('insert','update','delete') NOT NULL,
  `actor_id` int DEFAULT NULL,
  `db_account` varchar(288) NOT NULL,
  `before_data` json DEFAULT NULL,
  `after_data` json DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_audit_entity` (`table_name`,`row_id`,`id`),
  KEY `idx_audit_actor` (`actor_id`,`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
