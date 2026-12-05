SET NAMES utf8mb4;

CREATE TABLE `schema_migrations` (
  `version` char(3) NOT NULL,
  `checksum` char(64) NOT NULL,
  `applied_at` datetime DEFAULT NULL,
  PRIMARY KEY (`version`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
