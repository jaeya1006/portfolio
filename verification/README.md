# 포트폴리오 검증 기록

[결과 요약](https://jaeya1006.github.io/portfolio/verification/index.html) · [신한 딜리버리](https://github.com/ShinhanDSProject/shinhan-delivery/tree/8cf27de19f0d7e3199faef8d1fb2bdc57057a5b8) · [DART Insight](https://github.com/ShinhanDSProject/dart-insight/tree/300e0209ac51f3d9681e8f9ffd940fe3bbbadf0e)

2026년 12월 28일에 팀 프로젝트 코드를 따로 복제해 검증했습니다. 당시 서비스 구현과 테스트는 두 팀 저장소에 있습니다. 여기 있는 추가 테스트와 성능 측정 도구는 포트폴리오를 정리하면서 Codex를 활용해 작성했습니다.

## 검증 범위

| 자료 | 확인한 내용 |
| --- | --- |
| [checks.csv](checks.csv) | 기존 테스트 53개를 H2 2.4.240과 MariaDB 12.3.3에서 각각 실행했습니다. 신한 딜리버리 18개, DART Insight 35개입니다. 단위 테스트와 통합 테스트가 포함됩니다. |
| [supplement.csv](supplement.csv) | 정산 롤백, 알림 커밋 경계와 뉴스 사용량 경쟁을 MariaDB에서 각각 별도로 확인했습니다. |
| [stats.csv](stats.csv) | 통계 API의 측정 순서, 요청 수, 지연 시간, 초당 처리량을 담았습니다. round 0은 예열입니다. |
| [removal.csv](removal.csv) | 세 건씩 동시에 삭제 요청을 보냈을 때의 응답과 잔여 행 수입니다. |
| [restore.csv](restore.csv) | 로그인 복구 컴포넌트만 교체해 같은 테스트 두 개를 실행하고 StrictMode의 모의 API 호출 횟수를 기록했습니다. |
| [plans.json](plans.json) | SQL 세 종류의 7회 실행 시간과 마지막 실행 계획을 기본 스키마와 인덱스 추가 조건에서 기록했습니다. |
| [expiry.csv](expiry.csv) | 원본과 갱신 잠금 실험에서 10분 캐시 만료 후 발생한 집계 쿼리 수입니다. |

### 재현 환경

macOS, Homebrew MariaDB, Python 3.9 이상, Git, JDK 17과 21을 사용했습니다. 기본 java와 javac는 21입니다. 신한 딜리버리는 Gradle 도구 체인으로 Java 17을 사용합니다. 아래 예시는 실험 전용 폴더에서 시작합니다. 디스크에 여유 공간을 두고 다른 부하 작업을 멈춘 상태에서 실행하는 편이 좋습니다.

```sh
git clone https://github.com/jaeya1006/portfolio.git
git clone https://github.com/ShinhanDSProject/shinhan-delivery.git
git clone https://github.com/ShinhanDSProject/dart-insight.git
git -C shinhan-delivery checkout --detach 8cf27de19f0d7e3199faef8d1fb2bdc57057a5b8
git -C dart-insight checkout --detach 300e0209ac51f3d9681e8f9ffd940fe3bbbadf0e
```

깨끗한 복사본을 사용합니다. 스크립트는 Gradle을 오프라인으로 실행합니다. 처음 실행할 때 필요한 의존성이 로컬에 없다면 아래처럼 두 프로젝트의 Gradle 캐시를 먼저 준비합니다. 새로 복제한 경로에서 DB 접속 환경 변수나 개인 설정 파일 없이 실행합니다.

```sh
(cd shinhan-delivery && ./gradlew testClasses dependencies --configuration testRuntimeClasspath)
(cd dart-insight/backend && ./gradlew bootJar testClasses dependencies --configuration testRuntimeClasspath)
```

Gradle의 dependencies 작업은 일부 의존성의 메타데이터만 내려받을 수 있습니다. 처음부터 로컬 캐시를 채워야 한다면 검증 스크립트에서 Gradle 명령의 `--offline` 옵션을 빼고 복사본에서 실행합니다.

### 기능 테스트

```sh
python3 -B portfolio/verification/verify.py . results.csv
```

[verify.py](verify.py)가 임시 폴더에 두 프로젝트의 빌드 파일과 소스를 복사합니다. H2 검증에는 기본 테스트 설정을 쓰고 MariaDB 검증에는 새로 띄운 로컬 전용 인스턴스의 서로 다른 스키마를 사용합니다. 기존 프로젝트의 테스트를 마친 뒤 해당 복사본에만 추가 검증 클래스를 넣습니다. 결과는 results.csv, 실행 과정은 results.log에 남습니다. 기존 결과를 덮어쓰지 않으므로 재실행 때는 새 파일명을 지정합니다.

- [SettlementRollbackTest.java](SettlementRollbackTest.java)에서는 취소 서비스가 상태 변경 이벤트를 보내면 테스트 전용 동기 리스너가 JPA 변경을 DB로 보냅니다. 같은 트랜잭션에서 환불·보상 이력 2건이 보이면 예외를 발생시킵니다. 트랜잭션 밖에서 잔액, 이력, 배송·매칭·차량 상태를 다시 읽습니다. 그 뒤 같은 요청을 두 번 호출해 첫 재시도에서만 정산되는지 확인합니다.
- [NotificationBoundaryTest.java](NotificationBoundaryTest.java)는 임시 MariaDB에서 알림을 받는 회원 두 명과 변경 문장 한 건을 준비합니다. 저장을 취소한 분석의 알림 시도가 0회인지 먼저 확인합니다. 이어 알림 저장 시도만 오류가 나도록 만든 DB 트리거를 이용해 분석 완료 상태와 문장이 남는지 확인합니다. 실패한 저장 시도 자체는 트랜잭션 밖에 남는 MEMORY 테이블로 셉니다. 트리거를 제거하고 완료 이벤트를 두 번 수동 재발행했을 때도 알림은 회원별 한 건씩입니다. 자동 복구는 검증하지 않습니다.
- [NewsBudgetRaceTest.java](NewsBudgetRaceTest.java)에서는 사용량을 19,999회로 초기화하고 스레드 100개가 동시에 사용 권한을 요청합니다. 정확히 1개가 승인되는지, 최종 사용량이 20,000인지, 다음 날짜에 다시 사용할 수 있는지 검사합니다. 외부 API는 호출하지 않습니다.

### 로그인 복구 요청의 중복 방지

일반 복제한 DART Insight 저장소에서 위에 고정한 리비전을 사용합니다. 이 실험에는 Node.js 22.23.4와 Vitest 3.2.7을 사용했습니다. 프런트엔드의 잠금 파일을 그대로 씁니다.

```sh
(cd dart-insight/frontend && npm ci --ignore-scripts --no-audit --no-fund)
python3 -B portfolio/verification/restore.py dart-insight restore-run.csv
```

[restore.py](restore.py)는 임시 폴더에 프런트엔드를 복사하고 [수정 당시의 두 테스트](https://github.com/ShinhanDSProject/dart-insight/blob/3c21c6721a21413f097051f89f1312a66563cd3e/frontend/src/shared/auth/AuthProvider.test.tsx)를 고정합니다. [수정 전](https://github.com/ShinhanDSProject/dart-insight/blob/bab566d9c4e15b4be87a0feaafb3213e420b118e/frontend/src/shared/auth/AuthProvider.tsx)과 [수정 후](https://github.com/ShinhanDSProject/dart-insight/commit/3c21c6721a21413f097051f89f1312a66563cd3e)의 AuthProvider 컴포넌트를 번갈아 넣습니다. 이 커밋들이 없는 얕은 복제본에서는 먼저 다음 명령으로 두 커밋을 가져옵니다.

```sh
git -C dart-insight fetch --depth=2 origin 3c21c6721a21413f097051f89f1312a66563cd3e
```

수정 전에는 첫 테스트가 호출 수 불일치로 실패하고, 수정 후에는 두 테스트가 통과해야 스크립트가 성공합니다. 첫 번째 테스트의 모의 함수가 한 번 불렸는지 검사한 결과를 읽고, 실패할 경우 Vitest가 기록한 실제 호출 수를 확인합니다. 두 번째 테스트는 처리가 끝난 뒤 컴포넌트를 다시 띄울 때 새 요청을 만드는지 확인합니다. 실제 소셜 로그인 API는 호출하지 않습니다.

### 통계 API 측정

```sh
python3 -B portfolio/verification/benchmark.py dart-insight run.csv
```

[benchmark.py](benchmark.py)는 DART Insight의 backend 복사본으로 두 실행 파일을 만듭니다. 하나는 원래 코드이고 다른 하나는 ServiceStatsService의 캐시 유지 시간만 0으로 바꿉니다. 두 서버와 DB는 127.0.0.1의 임시 포트를 사용합니다. 부하 발생기는 한 번에 한 서버만 호출합니다. 실험이 끝나면 서버를 종료하고 임시 디렉터리를 정리합니다.

1. [seed.sql](seed.sql)로 기업 100,000곳, 상장사 2,727곳, 연도별 보고서 1,000쌍을 생성합니다. 완료된 분석을 100건부터 시작해 1,000건으로 늘립니다. 건당 문장 변경 1,435개는 기존 검증 자료의 4건에서 나온 5,739개를 평균한 뒤 반올림한 값입니다. 합성 데이터의 텍스트는 짧은 예시 문자열입니다.
2. 데이터 규모를 바꿀 때마다 두 서버를 다시 띄웁니다. 응답 내용을 먼저 검사한 뒤 [StatsProbe.java](StatsProbe.java)의 HTTP/1.1 클라이언트로 각 조건을 15초씩 예열합니다. 작업자 50개가 응답을 받은 뒤 다음 요청을 보내며 15초 뒤 신규 요청을 멈추고 진행 중인 응답을 기다립니다.
3. 캐시 미사용과 적중을 한 쌍으로 6회 측정합니다. 홀수 회차는 미사용부터, 짝수 회차는 적중부터 시작합니다. 응답 상태와 세 집계값을 확인합니다. 상태가 200이 아니거나 값이 다르면 실행을 중지합니다.
4. 응답 본문을 받기까지 걸린 시간을 오름차순으로 정렬합니다. 각 회차에서 순번 ⌈요청 수 × 0.95⌉에 해당하는 값을 p95로 사용했습니다. CSV에 기록한 회차별 p95 여섯 개 중 가운데 두 값의 평균을 대표값으로 삼았습니다. 모든 요청을 한데 합친 백분위수와는 계산 방식이 다릅니다.

Apple M5, 메모리 24GB, 서버별 최대 힙 1GiB, DB 연결 풀 10개, InnoDB 버퍼 풀 128MiB의 로컬 환경입니다. 측정 중 캐시가 만료되지 않았습니다. 캐시가 없을 때의 응답 시간에는 DB 연결을 기다린 시간도 포함됩니다. 같은 노트북의 서버, DB, 부하 도구가 자원을 공유해 회차별 편차가 큽니다. 이 수치로 운영 환경의 처리량이나 실제 이용자의 전체 화면 로딩 시간을 예측할 수 없습니다.

### 동시 삭제와 회원 잠금

```sh
python3 -B portfolio/verification/removal.py dart-insight removals.csv
```

[removal.py](removal.py)는 [기존 회귀 테스트](https://github.com/ShinhanDSProject/dart-insight/blob/300e0209ac51f3d9681e8f9ffd940fe3bbbadf0e/backend/src/test/java/com/dartinsight/favorite/controller/FavoriteCompanyApiTest.java)의 동시 삭제 시나리오와 데이터 준비 코드를 재사용합니다. 응답이 204가 아닌 경우도 모두 기록하려고 별도 복사본에서 해당 메서드의 단언을 CSV 기록으로 바꾸고 10회 반복합니다. 매회 같은 회원과 같은 기업으로 삭제 요청 3건을 보냅니다. 요청 순서는 완료 순서와 다를 수 있습니다. 테스트용 연결 풀은 기본값인 2개입니다.

- 비교본은 [삭제 메서드](https://github.com/ShinhanDSProject/dart-insight/blob/300e0209ac51f3d9681e8f9ffd940fe3bbbadf0e/backend/src/main/java/com/dartinsight/favorite/service/FavoriteCompanyService.java)의 회원 행 잠금만 회원 존재 확인으로 교체합니다. 원본은 회원 행 잠금을 유지합니다. 서로 다른 새 스키마를 사용합니다.
- 세 요청 모두 204를 반환하고 남은 관심 기업이 0건일 때만 `meets_contract=1`로 기록합니다. 결과는 동시 실행 순서에 따라 달라질 수 있습니다. 프로젝트 시점의 [MariaDB 11.4 실험](https://github.com/ShinhanDSProject/dart-insight/pull/336#discussion_r4373726318)과는 별개입니다.

### SQL 실행 계획

```sh
python3 -B portfolio/verification/plans.py dart-insight plans-run.json
```

[plans.py](plans.py)는 Flyway 적용 후 앱을 종료하고 [seed.sql](seed.sql)로 분석 1,000건과 문장 변경 1,435,000건을 생성합니다. 먼저 기본 스키마에서 측정하고, 같은 임시 DB에 `analysis(status)` 인덱스를 더해 다시 측정합니다. 각 조건에서 통계를 갱신한 후 카운트가 맞는지 확인합니다. 각 쿼리의 `ANALYZE FORMAT=JSON`을 7회 실행해 `query_block.r_total_time_ms` 전부와 중앙값, 마지막 실행 계획을 기록합니다. 상장사 수와 완료 분석 수는 JPA 집계와 같은 조건의 SQL이고, 문장 변경 수는 [원본 JDBC 쿼리](https://github.com/ShinhanDSProject/dart-insight/blob/300e0209ac51f3d9681e8f9ffd940fe3bbbadf0e/backend/src/main/java/com/dartinsight/analysis/repository/TextChangeStore.java#L131-L135)입니다.

모든 분석의 상태가 완료인 합성 데이터입니다. 실제 분포와 다를 수 있고, 인덱스 추가 전후의 실행 시간이 조금 다르더라도 그 차이가 다른 데이터에서도 반복된다고 해석할 수 없습니다.

### 10분 캐시 만료 후 동시 요청

```sh
python3 -B portfolio/verification/expiry.py dart-insight expiry-run.csv
```

[expiry.py](expiry.py)는 원래 10분 캐시를 쓰는 서버와 갱신 구간에만 잠금을 추가한 실험용 복사본을 각기 별도 프로세스에 띄웁니다. 후자는 잠금을 획득한 후 현재 시각과 캐시를 다시 읽습니다. 잠금은 JVM 하나에서만 유효하며 팀 코드에는 반영하지 않았습니다.

1. 서버별로 최초 한 번 집계한 뒤 연결을 미리 연 클라이언트 50개를 동시에 출발시켜 캐시 적중 시 집계가 발생하지 않는지 확인합니다.
2. 601초 이상 기다린 뒤 서버별 50개 요청을 한 번씩 보내고, 바로 50개 요청을 다시 보냅니다. 이 과정을 두 번 반복하며 서버 측정 순서를 바꿉니다. 총 대기 시간은 20분 이상입니다.
3. 요청 구간에만 일회용 DB의 일반 쿼리 로그를 활성화하고, 앱에서 실행한 세 종류의 COUNT를 따로 셉니다. 세 숫자는 같은 집계의 서로 다른 SQL입니다. 같은 시각에 갱신한 요청이 있을 수 있어 `distinct_counted_at`은 참고용입니다. 로그 원문은 임시 DB와 함께 지웁니다.
4. 모든 HTTP 상태가 200이고 응답 세 값이 2,727 / 1,000 / 1,435,000인지 확인합니다. `first`는 첫 요청, `expired`는 만료 후 50건, `hit`는 직후 50건입니다. 이 실험의 목적은 집계 횟수 확인입니다. 클라이언트와 쿼리 로깅 설정이 다른 [통계 API 벤치마크](stats.csv)와 지연 시간을 비교할 수 없습니다.
