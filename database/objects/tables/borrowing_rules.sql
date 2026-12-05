SET NAMES utf8mb4;

CREATE TABLE `borrowing_rules` (
  `id` int NOT NULL,
  `max_books` int NOT NULL,
  `loan_days` int NOT NULL,
  `max_renewals` int NOT NULL DEFAULT '1',
  PRIMARY KEY (`id`),
  CONSTRAINT `borrowing_rules_chk_1` CHECK ((`id` = 1)),
  CONSTRAINT `borrowing_rules_chk_2` CHECK ((`max_books` > 0)),
  CONSTRAINT `borrowing_rules_chk_3` CHECK ((`loan_days` > 0)),
  CONSTRAINT `chk_rules_books` CHECK ((`max_books` between 1 and 100)),
  CONSTRAINT `chk_rules_days` CHECK ((`loan_days` between 1 and 365)),
  CONSTRAINT `chk_rules_renewals` CHECK ((`max_renewals` between 0 and 10))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
