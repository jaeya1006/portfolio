package portfolio.checks;

import static org.assertj.core.api.Assertions.assertThat;

import com.dartinsight.DartInsightApplication;
import com.dartinsight.analysis.domain.Analysis;
import com.dartinsight.analysis.domain.AnalysisCompleted;
import com.dartinsight.analysis.domain.TextChangeRow;
import com.dartinsight.analysis.domain.TextComparison;
import com.dartinsight.analysis.domain.TextStatus;
import com.dartinsight.analysis.repository.AnalysisRepository;
import com.dartinsight.analysis.service.AnalysisResultService;
import com.dartinsight.comparison.domain.ComparisonBasis;
import java.time.LocalDateTime;
import java.util.List;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.ApplicationEventPublisher;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.support.TransactionTemplate;

/** Only for the disposable MariaDB schema created by verify.py. No remote requests. */
@SpringBootTest(classes = DartInsightApplication.class)
class NotificationBoundaryTest {
    private static final String PREVIOUS = "20251114000001";
    private static final String CURRENT = "20261114000001";
    @Autowired AnalysisRepository analyses;
    @Autowired AnalysisResultService results;
    @Autowired JdbcTemplate db;
    @Autowired TransactionTemplate tx;
    @Autowired ApplicationEventPublisher events;

    private long prepare() {
        db.update("INSERT INTO company (corp_code,corp_name,created_at,updated_at) "
                + "VALUES ('00000001','Example',NOW(),NOW())");
        db.update("INSERT INTO report (rcept_no,corp_code,report_name,report_type,fiscal_year,period_end,"
                + "rcept_dt,correction,last_seen_at,created_at,updated_at) VALUES "
                + "(?,'00000001','Q3','Q3',2025,'2025-09-30','2025-11-14','NONE',NOW(),NOW(),NOW()),"
                + "(?,'00000001','Q3','Q3',2026,'2026-09-30','2026-11-14','NONE',NOW(),NOW(),NOW())",
                PREVIOUS, CURRENT);
        db.update("INSERT INTO watched_report (rcept_no,created_at) VALUES (?,NOW())", CURRENT);
        db.update("INSERT INTO app_user (id,created_at,updated_at) VALUES (1,NOW(),NOW()),(2,NOW(),NOW())");
        db.update("INSERT INTO favorite_company (user_id,corp_code,created_at) VALUES "
                + "(1,'00000001',NOW()),(2,'00000001',NOW())");
        var now = LocalDateTime.now();
        var analysis = Analysis.request("00000001", CURRENT, PREVIOUS, ComparisonBasis.YOY, null, now);
        analysis.start(now);
        return analyses.save(analysis).getId();
    }

    private void complete(long id) {
        var row = new TextChangeRow("MODIFIED", "PARAGRAPH", false, "MATCHED", "test", "test",
                new TextChangeRow.Side(PREVIOUS, 1, 1, "before"),
                new TextChangeRow.Side(CURRENT, 1, 1, "after"), null, null);
        results.saveAndComplete(id, List.of(), new TextComparison(TextStatus.COMPLETED, null, List.of(row)));
    }

    private void assertState(long id, String status, int changes, int notifications) {
        assertThat(db.queryForObject("SELECT status FROM analysis WHERE id=?", String.class, id)).isEqualTo(status);
        assertThat(db.queryForObject("SELECT COUNT(*) FROM text_change WHERE analysis_id=? AND current_text='after'",
                Integer.class, id)).isEqualTo(changes);
        assertThat(db.queryForObject("SELECT COUNT(*) FROM notification WHERE analysis_id=?",
                Integer.class, id)).isEqualTo(notifications);
    }

    @Test
    void rolledBackAnalysisDoesNotNotifyAndNotificationFailureDoesNotUndoResults() {
        long id = prepare();
        // MEMORY is deliberately non-transactional. It witnesses even a rolled-back INSERT.
        db.execute("CREATE TABLE probe_attempt (analysis_id BIGINT NOT NULL) ENGINE=MEMORY");
        db.execute("CREATE TRIGGER probe_fail BEFORE INSERT ON notification FOR EACH ROW BEGIN "
                + "INSERT INTO probe_attempt VALUES (NEW.analysis_id); "
                + "SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='test-only notification failure'; END");
        try {
            tx.executeWithoutResult(transaction -> {
                complete(id);
                transaction.setRollbackOnly();
            });
            assertState(id, "RUNNING", 0, 0);
            assertThat(db.queryForObject("SELECT COUNT(*) FROM probe_attempt", Integer.class)).isZero();

            complete(id);
            assertThat(db.queryForList("SELECT analysis_id FROM probe_attempt", Long.class)).containsExactly(id);
            assertState(id, "COMPLETED", 1, 0);
        } finally {
            db.execute("DROP TRIGGER probe_fail");
            db.execute("DROP TABLE probe_attempt");
        }

        // This replay is manual. The application does not provide a durable retry queue.
        for (int replay = 0; replay < 2; replay++) {
            tx.executeWithoutResult(ignored -> events.publishEvent(new AnalysisCompleted(id)));
            assertState(id, "COMPLETED", 1, 2);
            assertThat(db.queryForList("SELECT user_id FROM notification WHERE analysis_id=? ORDER BY user_id",
                    Long.class, id)).containsExactly(1L, 2L);
        }
    }
}
