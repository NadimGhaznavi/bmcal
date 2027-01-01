import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.SQLException;
import java.time.DayOfWeek;
import java.time.Duration;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneId;
import java.time.temporal.TemporalAdjusters;
import java.util.Properties;

/** UC-002. One JS7 task submits a request and follows the native publication. */
public final class GeoIpRequest {
    static LocalDate slot(Instant now) {
        // Match BMGeoIP's due_slot, including both occurrences of 01:00 in autumn.
        var local = now.atZone(ZoneId.of("America/Toronto"));
        var sunday = local.toLocalDate().with(TemporalAdjusters.previousOrSame(DayOfWeek.SUNDAY));
        return local.toLocalDate().equals(sunday) && local.getHour() < 1
            ? sunday.minusWeeks(1) : sunday;
    }

    static void request(Connection db, LocalDate slot) throws SQLException {
        try (var insert = db.prepareStatement("INSERT INTO BmCalRequest(slot) VALUES (?)")) {
            insert.setObject(1, slot);
            insert.executeUpdate();
        } catch (SQLException error) {
            if (error.getErrorCode() != 1062) throw error;
            System.out.println("Request already exists for " + slot);
        }
    }

    static boolean published(Connection db, LocalDate slot) throws SQLException {
        try (var query = db.createStatement();
             var rows = query.executeQuery("SELECT completed_slot FROM GeoIpRefresh")) {
            if (!rows.next()) throw new SQLException("Missing GeoIP refresh state");
            LocalDate completed = rows.getObject(1, LocalDate.class);
            return completed != null && !completed.isBefore(slot);
        }
    }

    public static void main(String[] args) throws Exception {
        var properties = new Properties();
        try (var stream = Files.newInputStream(Path.of("/geoip/database.properties"))) {
            properties.load(stream);
        }
        String url = (String) properties.remove("url");
        LocalDate slot = slot(Instant.now());
        try (var db = DriverManager.getConnection(url, properties)) {
            request(db, slot);
        }
        System.out.println("Waiting for BMGeoIP publication for " + slot);
        long start = System.nanoTime();
        while (System.nanoTime() - start < Duration.ofHours(7).toNanos()) {
            try (var db = DriverManager.getConnection(url, properties)) {
                if (published(db, slot)) {
                    System.out.println("BMGeoIP publication confirmed for " + slot);
                    return;
                }
            }
            Thread.sleep(30000);
        }
        throw new IllegalStateException("BMGeoIP publication still pending for " + slot);
    }
}
