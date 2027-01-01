import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.DriverManager;
import java.time.Instant;
import java.time.LocalDate;
import java.util.Properties;

public final class GeoIpTest {
    private static void slot(String instant, String date) {
        if (!GeoIpRequest.slot(Instant.parse(instant)).equals(LocalDate.parse(date)))
            throw new AssertionError(instant);
    }

    public static void main(String[] args) throws Exception {
        slot("2027-01-03T05:59:59Z", "2026-12-27");
        slot("2027-01-03T06:00:00Z", "2027-01-03");
        slot("2027-03-21T05:00:00Z", "2027-03-21");
        slot("2027-11-07T05:00:00Z", "2027-11-07");
        slot("2027-11-07T06:00:00Z", "2027-11-07");
        var props = new Properties();
        try (var in = Files.newInputStream(Path.of(args[0]))) {
            props.load(in);
        }
        try (var db = DriverManager.getConnection((String)props.remove("url"), props)) {
            var slot = GeoIpRequest.slot(Instant.now());
            if (args[1].equals("pending")) {
                GeoIpRequest.request(db, slot);
                GeoIpRequest.request(db, slot);
                if (GeoIpRequest.published(db, slot)) throw new AssertionError("Premature success");
            } else if (!GeoIpRequest.published(db, slot)) {
                throw new AssertionError("Missing publication");
            }
        }
    }
}
