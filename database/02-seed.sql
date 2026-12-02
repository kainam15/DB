SET NAMES utf8mb4;
USE library;
INSERT INTO categories (name) VALUES ('计算机'),('文学'),('数学');
INSERT INTO books (isbn,title,author,publisher,category_id) VALUES
('9787111544937','计算机网络','谢希仁','电子工业出版社',1),
('9787111213826','数据结构','严蔚敏','清华大学出版社',1),
('9787020002207','红楼梦','曹雪芹','人民文学出版社',2),
('9787040396638','高等数学','同济大学数学系','高等教育出版社',3);
INSERT INTO book_copies(book_id,barcode,location) VALUES
(1,'B001','A-01'),(1,'B002','A-01'),(2,'B003','A-02'),(3,'B004','B-01'),(4,'B005','C-01');
INSERT INTO borrowing_rules VALUES(1,5,30);
