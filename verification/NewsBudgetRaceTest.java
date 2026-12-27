package portfolio.checks;

import static org.assertj.core.api.Assertions.assertThat;

import com.dartinsight.DartInsightApplication;
import com.dartinsight.news.repository.NewsCallUsageStore;
import java.sql.Date;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;

@SpringBootTest(classes = DartInsightApplication.class,
    properties = "spring.datasource.hikari.maximum-pool-size=10")
class NewsBudgetRaceTest {
    @Autowired NewsCallUsageStore usage;
    @Autowired JdbcTemplate jdbc;

    @Test
    void oneRemainingSlotIsGrantedOnlyOnce() throws Exception {
        LocalDate day = LocalDate.of(2026, 11, 3);
        jdbc.update("INSERT INTO news_call_usage (usage_date,call_count) VALUES (?,19999)", Date.valueOf(day));
        int workers = 100;
        var ready = new CountDownLatch(workers);
        var go = new CountDownLatch(1);
        var results = new ArrayList<Future<Boolean>>();
        try (var pool = Executors.newFixedThreadPool(workers)) {
            for (int i = 0; i < workers; i++) {
                results.add(pool.submit(() -> {
                    ready.countDown();
                    if (!go.await(20, TimeUnit.SECONDS)) throw new IllegalStateException("Start timeout");
                    return usage.tryUse(day, 20_000);
                }));
            }
            assertThat(ready.await(15, TimeUnit.SECONDS)).isTrue();
            go.countDown();
            int granted = 0;
            for (var result : results) {
                if (result.get(30, TimeUnit.SECONDS)) granted++;
            }
            assertThat(granted).isEqualTo(1);
        }
        assertThat(jdbc.queryForObject("SELECT call_count FROM news_call_usage WHERE usage_date=?",
            Integer.class, Date.valueOf(day))).isEqualTo(20_000);
        assertThat(usage.tryUse(day.plusDays(1), 20_000)).isTrue();
    }
}
