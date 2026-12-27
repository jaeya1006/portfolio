# 포트폴리오 검증 기록

[결과 요약](https://jaeya1006.github.io/portfolio/verification/index.html) · [신한 딜리버리](https://github.com/ShinhanDSProject/shinhan-delivery/tree/8cf27de19f0d7e3199faef8d1fb2bdc57057a5b8) · [DART Insight](https://github.com/ShinhanDSProject/dart-insight/tree/300e0209ac51f3d9681e8f9ffd940fe3bbbadf0e)

2026년 12월 28일에 팀 프로젝트 코드를 따로 복제해 검증했습니다. 당시 서비스 구현과 테스트는 두 팀 저장소에 있습니다. 여기 있는 추가 테스트와 성능 측정 도구는 포트폴리오를 정리하면서 Codex를 활용해 작성했습니다.

## 검증 범위

| 자료 | 확인한 내용 |
| --- | --- |
| [checks.csv](checks.csv) | 기존 테스트 39개를 H2 2.4.240과 MariaDB 12.3.3에서 각각 실행했습니다. 신한 딜리버리 18개, DART Insight 21개입니다. 단위 테스트와 통합 테스트가 포함됩니다. |
| [supplement.csv](supplement.csv) | 정산 롤백과 뉴스 사용량 경쟁을 MariaDB에서 각각 별도로 확인했습니다. |
| [stats.csv](stats.csv) | 통계 API의 측정 순서, 요청 수, 지연 시간, 초당 처리량을 담았습니다. round 0은 예열입니다. |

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

Gradle의 dependencies 작업은 일부 의존성의 메타데이터만 내려받을 수 있습니다. 처음부터 로컬 캐시를 채워야 한다면 두 스크립트에서 Gradle 명령의 `--offline` 옵션을 빼고 복사본에서 실행합니다.

### 기능 테스트

```sh
python3 -B portfolio/verification/verify.py . results.csv
```

[verify.py](verify.py)가 임시 폴더에 두 프로젝트의 빌드 파일과 소스를 복사합니다. H2 검증에는 기본 테스트 설정을 쓰고 MariaDB 검증에는 새로 띄운 로컬 전용 인스턴스의 서로 다른 스키마를 사용합니다. 기존 프로젝트의 테스트를 마친 뒤 해당 복사본에만 추가 검증 클래스를 넣습니다. 결과는 results.csv, 실행 과정은 results.log에 남습니다. 기존 결과를 덮어쓰지 않으므로 재실행 때는 새 파일명을 지정합니다.

- [SettlementRollbackTest.java](SettlementRollbackTest.java)에서는 취소 서비스가 상태 변경 이벤트를 보내면 테스트 전용 동기 리스너가 JPA 변경을 DB로 보냅니다. 같은 트랜잭션에서 환불·보상 이력 2건이 보이면 예외를 발생시킵니다. 트랜잭션 밖에서 잔액, 이력, 배송·매칭·차량 상태를 다시 읽습니다. 그 뒤 같은 요청을 두 번 호출해 첫 재시도에서만 정산되는지 확인합니다.
- [NewsBudgetRaceTest.java](NewsBudgetRaceTest.java)에서는 사용량을 19,999회로 초기화하고 스레드 100개가 동시에 사용 권한을 요청합니다. 정확히 1개가 승인되는지, 최종 사용량이 20,000인지, 다음 날짜에 다시 사용할 수 있는지 검사합니다. 외부 API는 호출하지 않습니다.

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
