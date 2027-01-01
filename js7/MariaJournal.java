package js7.journal.file;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.io.RandomAccessFile;
import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.util.HashSet;
import java.util.Properties;
import java.util.Set;
import java.util.regex.Pattern;

import static java.nio.file.StandardCopyOption.ATOMIC_MOVE;
import static java.nio.file.StandardCopyOption.REPLACE_EXISTING;

/** UC-001. One standalone JS7 writer per component, with disposable local files. */
public final class MariaJournal {
    private static final int CHUNK = 256 * 1024;
    private final String component;
    private final String url;
    private final Properties credentials = new Properties();

    public MariaJournal(String component, Path settings) throws IOException {
        if (!component.equals("controller") && !component.equals("agent"))
            throw new IllegalArgumentException("Expected controller or agent");
        this.component = component;
        try (InputStream in = Files.newInputStream(settings)) {
            credentials.load(in);
        }
        url = (String) credentials.remove("url");
        if (url == null || !url.startsWith("jdbc:mariadb:"))
            throw new IOException("Missing MariaDB journal URL");
    }

    private Connection connect() throws SQLException {
        return DriverManager.getConnection(url, credentials);
    }

    // The first call publishes the finished snapshot. Later calls save only the appended bytes.
    public void save(Path file, long from, long end) throws SQLException, IOException {
        if (from == end) return;
        if (from < 0 || from > end) throw new IOException("Invalid journal range");
        String name = file.getFileName().toString();
        try (Connection db = connect(); RandomAccessFile input = new RandomAccessFile(file.toFile(), "r")) {
            db.setAutoCommit(false);
            String sql = from == 0
                ? "INSERT INTO bmcal_segment (length_bytes, component, segment) VALUES (?, ?, ?)"
                : "UPDATE bmcal_segment SET length_bytes=? WHERE component=? AND segment=? AND length_bytes=?";
            try (PreparedStatement head = db.prepareStatement(sql);
                 PreparedStatement part = db.prepareStatement(
                     "INSERT INTO bmcal_chunk (component, segment, byte_offset, payload) VALUES (?,?,?,?)")) {
                head.setLong(1, end);
                head.setString(2, component);
                head.setString(3, name);
                if (from != 0) head.setLong(4, from);
                if (head.executeUpdate() != 1) throw new IOException("Unexpected journal offset for " + name);
                input.seek(from);
                part.setString(1, component);
                part.setString(2, name);
                for (long pos = from; pos < end; ) {
                    byte[] bytes = new byte[(int) Math.min(CHUNK, end - pos)];
                    input.readFully(bytes);
                    part.setLong(3, pos);
                    part.setBytes(4, bytes);
                    part.executeUpdate();
                    pos += bytes.length;
                }
                db.commit();
            } catch (SQLException | IOException failure) {
                db.rollback();
                throw failure;
            }
        }
    }

    public void restore(Path directory) throws SQLException, IOException {
        Pattern allowed = Pattern.compile(component + "--[0-9]+[.]journal");
        Set<String> restored = new HashSet<>();
        try (Connection db = connect();
             PreparedStatement heads = db.prepareStatement(
                 "SELECT segment, length_bytes FROM bmcal_segment WHERE component=?");
             PreparedStatement chunks = db.prepareStatement(
                 "SELECT byte_offset, payload FROM bmcal_chunk WHERE component=? AND segment=? ORDER BY byte_offset")) {
            heads.setString(1, component);
            chunks.setString(1, component);
            Files.createDirectories(directory);
            try (ResultSet rows = heads.executeQuery()) {
                while (rows.next()) {
                    String name = rows.getString(1);
                    if (!allowed.matcher(name).matches()) throw new IOException("Invalid journal filename");
                    chunks.setString(2, name);
                    Path tmp = Files.createTempFile(directory, ".bmcal-", ".part");
                    try {
                        try (OutputStream out = Files.newOutputStream(tmp); ResultSet data = chunks.executeQuery()) {
                            long offset = 0;
                            while (data.next()) {
                                if (data.getLong(1) != offset) throw new IOException("Gap in " + name);
                                byte[] bytes = data.getBytes(2);
                                out.write(bytes);
                                offset += bytes.length;
                            }
                            if (offset != rows.getLong(2) || offset == 0)
                                throw new IOException("Incomplete journal " + name);
                        }
                        Files.move(tmp, directory.resolve(name), ATOMIC_MOVE, REPLACE_EXISTING);
                        restored.add(name);
                    } finally {
                        Files.deleteIfExists(tmp);
                    }
                }
            }
        }
        // Refuse to mix a pre-existing filesystem deployment with an empty or different catalog.
        try (var files = Files.list(directory)) {
            if (files.map(p -> p.getFileName().toString())
                    .anyMatch(n -> allowed.matcher(n).matches() && !restored.contains(n)))
                throw new IOException("Unmanaged local journal in " + directory);
        }
    }

    public void release(Path file) throws SQLException {
        delete(file.getFileName().toString());
    }

    public void reset() throws SQLException {
        delete(null);
    }

    private void delete(String name) throws SQLException {
        String where = " WHERE component=?" + (name == null ? "" : " AND segment=?");
        try (Connection db = connect()) {
            db.setAutoCommit(false);
            try {
                for (String table : new String[]{"bmcal_chunk", "bmcal_segment"}) {
                    try (PreparedStatement stmt = db.prepareStatement("DELETE FROM " + table + where)) {
                        stmt.setString(1, component);
                        if (name != null) stmt.setString(2, name);
                        stmt.executeUpdate();
                    }
                }
                db.commit();
            } catch (SQLException failure) {
                db.rollback();
                throw failure;
            }
        }
    }
}
