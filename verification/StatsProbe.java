import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.util.Arrays;
import java.util.Locale;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;

/** Local HTTP/1.1 load probe. Each worker issues its next request after the last body arrives. */
public final class StatsProbe {
    private static final int WORKERS = 50;
    private static final int SECONDS = 15;
    private static final int ROUNDS = 6;
    private static final HttpClient CLIENT = HttpClient.newBuilder()
        .version(HttpClient.Version.HTTP_1_1).connectTimeout(Duration.ofSeconds(5)).build();

    private static final class Samples {
        private long[] values = new long[16384];
        private int n;

        void add(long duration) {
            if (n == values.length) values = Arrays.copyOf(values, n * 2);
            values[n++] = duration;
        }
    }

    private static double quantileMs(long[] sorted, double p) {
        return sorted[(int) Math.ceil(sorted.length * p) - 1] / 1_000_000.0;
    }

    private static void measure(int port, int rows, int round, String mode) throws Exception {
        var request = HttpRequest.newBuilder(URI.create("http://127.0.0.1:" + port + "/api/stats"))
            .timeout(Duration.ofSeconds(20)).GET().build();
        String analyses = "\"completedAnalyses\":" + rows + ",";
        String changes = "\"textChanges\":" + rows * 1435 + ",";
        var ready = new CountDownLatch(WORKERS);
        var go = new CountDownLatch(1);
        var errors = new AtomicInteger();
        long[] until = new long[1];
        var futures = new java.util.ArrayList<Future<Samples>>();
        long start;
        try (var pool = Executors.newFixedThreadPool(WORKERS)) {
            for (int i = 0; i < WORKERS; i++) {
                futures.add(pool.submit(() -> {
                    var samples = new Samples();
                    ready.countDown();
                    go.await();
                    while (System.nanoTime() < until[0]) {
                        long before = System.nanoTime();
                        var reply = CLIENT.send(request, HttpResponse.BodyHandlers.ofString());
                        long elapsed = System.nanoTime() - before;
                        String body = reply.body();
                        if (reply.statusCode() != 200 || !body.contains("\"listedCompanies\":2727,")
                                || !body.contains(analyses) || !body.contains(changes)) {
                            errors.incrementAndGet();
                        }
                        samples.add(elapsed);
                    }
                    return samples;
                }));
            }
            ready.await();
            start = System.nanoTime();
            until[0] = start + SECONDS * 1_000_000_000L;
            go.countDown();
        }
        double time = (System.nanoTime() - start) / 1e9;
        int n = 0;
        for (var f : futures) n += f.get().n;
        var times = new long[n];
        int offset = 0;
        for (var f : futures) {
            var unit = f.get();
            System.arraycopy(unit.values, 0, times, offset, unit.n);
            offset += unit.n;
        }
        Arrays.sort(times);
        if (errors.get() != 0) throw new IllegalStateException("Unexpected response count: " + errors.get());
        System.out.printf(Locale.ROOT, "%d,%d,%s,%d,%d,%.4f,%d,%d,%.3f,%.3f,%.3f,%.2f%n",
            rows, round, mode, WORKERS, SECONDS, time, n, errors.get(),
            quantileMs(times, .50), quantileMs(times, .95), quantileMs(times, .99), n / time);
    }

    public static void main(String[] args) throws Exception {
        int rows = Integer.parseInt(args[0]);
        int off = Integer.parseInt(args[1]);
        int on = Integer.parseInt(args[2]);
        // Round 0 is warm-up only. Alternate the starting variant in the six measured pairs.
        for (int r = 0; r <= ROUNDS; r++) {
            boolean firstOff = r % 2 == 1;
            for (boolean uncached : new boolean[]{firstOff, !firstOff}) {
                measure(uncached ? off : on, rows, r, uncached ? "ttl0" : "ttl600");
            }
        }
        CLIENT.close();
    }
}
