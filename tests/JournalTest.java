import js7.journal.file.MariaJournal;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.sql.DriverManager;
import java.util.Arrays;
import java.util.Properties;
import java.util.Random;

/** UC-001 / T2 and T3. Run only in the disposable catalog created by scripts/test. */
public class JournalTest {
    public static void main(String[] args) throws Exception {
        Path settings = Path.of(args[0]);
        Path dir = settings.getParent();
        MariaJournal controller = new MariaJournal("controller", settings);
        MariaJournal agent = new MariaJournal("agent", settings);
        Path first = dir.resolve("controller--0.journal");
        Path second = dir.resolve("controller--42.journal");
        Path other = dir.resolve("agent--0.journal");
        byte[] content = new byte[600001];
        new Random(1).nextBytes(content);
        Files.write(first, content);
        controller.save(first, 0, content.length);
        Files.writeString(first, "BMCal 🐻\n", StandardOpenOption.APPEND);
        controller.save(first, content.length, Files.size(first));
        byte[] expected = Files.readAllBytes(first);
        Files.writeString(second, "next snapshot");
        controller.save(second, 0, Files.size(second));
        Files.writeString(other, "agent snapshot");
        agent.save(other, 0, Files.size(other));
        Files.delete(first);
        Files.delete(second);
        Files.delete(other);
        controller.restore(dir);
        if (!Arrays.equals(expected, Files.readAllBytes(first)) || Files.exists(other))
            throw new AssertionError("Controller journal bytes or isolation");
        controller.release(first);
        Files.delete(first);
        Files.delete(second);
        controller.restore(dir);
        if (Files.exists(first) || !Files.readString(second).equals("next snapshot"))
            throw new AssertionError("Retention");
        controller.reset();
        Files.delete(second);
        controller.restore(dir);
        agent.restore(dir);
        if (Files.exists(second) || !Files.readString(other).equals("agent snapshot"))
            throw new AssertionError("Reset crossed component boundary");
        System.out.println("T2 PASS - append, byte identity, rotation, release and separate Agent");

        Properties config = new Properties();
        try (var input = Files.newInputStream(settings)) { config.load(input); }
        String url = (String) config.remove("url");
        try (var db = DriverManager.getConnection(url, config); var stmt = db.createStatement()) {
            if (stmt.executeUpdate("DELETE FROM bmcal_chunk WHERE component='agent'") != 1)
                throw new AssertionError("Missing fixture");
        }
        Files.delete(other);
        try {
            agent.restore(dir);
            throw new AssertionError("Accepted missing bytes");
        } catch (IOException expectedFailure) {
            if (!expectedFailure.getMessage().contains("Incomplete journal") || Files.exists(other))
                throw expectedFailure;
        }
        agent.reset();
        System.out.println("T3 PASS - incomplete segment rejected before publication");
    }
}
