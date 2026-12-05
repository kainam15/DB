import java.sql.*;

public class LibraryJdbc {
    static void update(Connection c, String sql, Object... args)
            throws SQLException {
        try (PreparedStatement p = c.prepareStatement(sql)) {
            for (int i = 0; i < args.length; i++) p.setObject(i+1, args[i]);
            if (p.executeUpdate() != 1) throw new SQLException("Unexpected row count");
        }
    }
    static String scalar(Connection c, String sql) throws SQLException {
        try (Statement s = c.createStatement(); ResultSet r = s.executeQuery(sql)) {
            if (!r.next()) throw new SQLException("No result");
            return r.getString(1);
        }
    }
    static void check(boolean ok) throws SQLException {
        if (!ok) throw new SQLException("Unexpected result");
    }
    public static void main(String[] args) throws SQLException {
        String host = System.getenv().getOrDefault("DB_HOST", "127.0.0.1");
        int port = Integer.parseInt(System.getenv().getOrDefault("DB_PORT", "3308"));
        String database = System.getenv().getOrDefault("DB_NAME", "library");
        String url = "jdbc:mysql://" + host + ":" + port + "/" + database;
        String user = System.getenv().getOrDefault("DB_USER", "library");
        String pwd = System.getenv("DB_PASSWORD");
        if (pwd == null) throw new IllegalArgumentException("Set DB_PASSWORD");
        try (Connection c = DriverManager.getConnection(url, user, pwd)) {
            c.setAutoCommit(false);
            try {
                try (PreparedStatement p = c.prepareStatement(
                        "SELECT id,title,author FROM books WHERE id>=? ORDER BY id")) {
                    p.setInt(1, 1);
                    try (ResultSet r = p.executeQuery()) {
                        while (r.next()) System.out.printf("%d | %s | %s%n",
                                r.getInt(1), r.getString(2), r.getString(3));
                    }
                }
                try (Statement s = c.createStatement()) {
                    s.execute("CREATE TEMPORARY TABLE exp72_demo "
                            + "(id INT PRIMARY KEY,title VARCHAR(200)) ENGINE=InnoDB");
                }
                c.commit();
                update(c,"INSERT INTO exp72_demo VALUES (?,?)",1,"测试图书");
                c.commit();
                update(c,"UPDATE exp72_demo SET title=? WHERE id=?","修改图书",1);
                c.commit();
                check("修改图书".equals(scalar(c,"SELECT title FROM exp72_demo WHERE id=1")));
                update(c,"DELETE FROM exp72_demo WHERE id=?",1);
                c.rollback();
                check("1".equals(scalar(c,"SELECT COUNT(*) FROM exp72_demo WHERE id=1")));
                update(c,"DELETE FROM exp72_demo WHERE id=?",1);
                c.commit();
                check("0".equals(scalar(c,"SELECT COUNT(*) FROM exp72_demo")));
                System.out.println("CRUD and rollback PASS");
            } catch (SQLException | RuntimeException e) {
                c.rollback();
                throw e;
            }
        }
    }
}
