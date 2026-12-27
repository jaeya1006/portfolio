package portfolio.checks;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.example.shinhandelivery.ShinhanDeliveryApplication;
import com.example.shinhandelivery.delivery.entity.DeliveryRequest;
import com.example.shinhandelivery.delivery.entity.DeliveryStatus;
import com.example.shinhandelivery.delivery.entity.Matching;
import com.example.shinhandelivery.delivery.entity.MatchingStatus;
import com.example.shinhandelivery.delivery.event.DeliveryStatusChangedEvent;
import com.example.shinhandelivery.delivery.repository.DeliveryRequestRepository;
import com.example.shinhandelivery.delivery.repository.MatchingRepository;
import com.example.shinhandelivery.delivery.service.DeliveryCancellationService;
import com.example.shinhandelivery.member.entity.Member;
import com.example.shinhandelivery.member.entity.MemberRole;
import com.example.shinhandelivery.member.repository.MemberRepository;
import com.example.shinhandelivery.payment.entity.PointWallet;
import com.example.shinhandelivery.payment.repository.PaymentRepository;
import com.example.shinhandelivery.vehicle.entity.Vehicle;
import com.example.shinhandelivery.vehicle.entity.VehicleStatus;
import com.example.shinhandelivery.vehicle.entity.VehicleType;
import com.example.shinhandelivery.vehicle.repository.VehicleRepository;
import jakarta.persistence.EntityManager;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.context.event.EventListener;
import org.springframework.jdbc.core.JdbcTemplate;

@SpringBootTest(classes = {ShinhanDeliveryApplication.class, SettlementRollbackTest.StopOnce.class})
class SettlementRollbackTest {
    @Autowired DeliveryCancellationService service;
    @Autowired MemberRepository members;
    @Autowired PaymentRepository wallets;
    @Autowired DeliveryRequestRepository deliveries;
    @Autowired MatchingRepository matches;
    @Autowired VehicleRepository vehicles;
    @Autowired JdbcTemplate jdbc;
    @Autowired StopOnce stop;

    // The synchronous listener runs inside the service transaction, before commit.
    @TestConfiguration(proxyBeanMethods = false)
    static class StopOnce {
        @Autowired EntityManager em;
        @Autowired JdbcTemplate jdbc;
        Long target;

        @EventListener
        public void beforeCommit(DeliveryStatusChangedEvent event) {
            if (!event.deliveryRequestId().equals(target) || event.status() != DeliveryStatus.CANCELLED) return;
            em.flush();
            assertThat(historyCount(jdbc, target)).isEqualTo(2);
            target = null;
            throw new IllegalStateException("test-only stop after flush");
        }
    }

    static int historyCount(JdbcTemplate jdbc, long id) {
        return jdbc.queryForObject("SELECT COUNT(*) FROM point_history WHERE reference_id=? "
            + "AND type IN ('REFUND','COURIER_COMPENSATION')", Integer.class, id);
    }

    private long account(String name, MemberRole role) {
        long id = members.save(Member.builder().email(name+"@example.com").name(name)
            .phoneNumber("010-0000-0000").role(role).password("fixture").build()).getId();
        wallets.save(PointWallet.builder().memberId(id).balance(0L).build());
        return id;
    }

    private long balance(long id) {
        return wallets.findByMemberId(id).orElseThrow().getBalance();
    }

    @Test
    void bothWritesRollBackAndRetrySettlesOnce() {
        long customer = account("buyer", MemberRole.CUSTOMER);
        long courier = account("driver", MemberRole.COURIER);
        long vehicle = vehicles.save(Vehicle.builder().memberId(courier).status(VehicleStatus.BUSY)
            .type(VehicleType.CAR).maxWeight(100).maxDistance(100).build()).getId();
        long id = deliveries.save(DeliveryRequest.builder().memberId(customer)
            .pickupAddress("A").dropoffAddress("B").weight(10).distance(5).feePoint(3000L)
            .paymentIdempotencyKey("test-only").status(DeliveryStatus.MATCHED).build()).getId();
        matches.save(Matching.of(id, vehicle));

        // No outer test transaction. Each return from cancel() crosses a real transaction boundary.
        stop.target = id;
        assertThatThrownBy(() -> service.cancel(customer, id))
            .isInstanceOf(IllegalStateException.class).hasMessage("test-only stop after flush");
        assertThat(balance(customer)).isZero();
        assertThat(balance(courier)).isZero();
        assertThat(historyCount(jdbc, id)).isZero();
        assertThat(deliveries.findById(id).orElseThrow().getStatus()).isEqualTo(DeliveryStatus.MATCHED);
        assertThat(matches.findByDeliveryRequestId(id).orElseThrow().getStatus()).isEqualTo(MatchingStatus.MATCHED);
        assertThat(vehicles.findById(vehicle).orElseThrow().getStatus()).isEqualTo(VehicleStatus.BUSY);

        for (int attempt = 0; attempt < 2; attempt++) {
            service.cancel(customer, id);
            assertThat(balance(customer)).isEqualTo(2000L);
            assertThat(balance(courier)).isEqualTo(1000L);
            assertThat(historyCount(jdbc, id)).isEqualTo(2);
            assertThat(deliveries.findById(id).orElseThrow().getStatus()).isEqualTo(DeliveryStatus.CANCELLED);
            assertThat(matches.findByDeliveryRequestId(id).orElseThrow().getStatus()).isEqualTo(MatchingStatus.CANCELLED);
            assertThat(vehicles.findById(vehicle).orElseThrow().getStatus()).isEqualTo(VehicleStatus.AVAILABLE);
        }
    }
}
