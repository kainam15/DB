SET NAMES utf8mb4;

ALTER TABLE books ADD FULLTEXT INDEX ft_books_title_author (title,author) WITH PARSER ngram;
