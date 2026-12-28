# 남윤재 · 백엔드 개발자

[웹 포트폴리오](https://jaeya1006.github.io/portfolio/) 　[PDF 3쪽](https://jaeya1006.github.io/portfolio/portfolio.pdf) 　[담당 기능별 커밋](https://jaeya1006.github.io/portfolio/verification/index.html#contributions) 　[검증 기록](https://jaeya1006.github.io/portfolio/verification/index.html)

신한DS SW아카데미의 두 팀 프로젝트에서 **실패할 때 함께 되돌릴 데이터와 그대로 남겨야 할 데이터**를 구분한 사례를 담았습니다.

| 프로젝트 | 제가 맡은 문제 | 구현과 검증 |
| --- | --- | --- |
| [신한 딜리버리](https://jaeya1006.github.io/portfolio/#settlement) | 배송 한 건에 취소 요청이 겹쳐도 환불과 배송원 보상은 각각 한 번만 지급해야 합니다. | [정산 구현](https://github.com/ShinhanDSProject/shinhan-delivery/commit/495159359092d7fd43b685139226ade4cbdb500c) · [동시 호출 100건](https://github.com/ShinhanDSProject/shinhan-delivery/blob/8cf27de19f0d7e3199faef8d1fb2bdc57057a5b8/src/test/java/com/example/shinhandelivery/delivery/service/DeliveryCancellationConcurrencyTest.java) · [커밋 직전 실패 실험](https://jaeya1006.github.io/portfolio/verification/index.html#supplement) |
| [DART Insight](https://jaeya1006.github.io/portfolio/#notification) | 관심 기업의 분석이 끝난 뒤 알림 저장에 실패해도 분석 결과는 남아야 합니다. | [분석 완료 알림](https://github.com/ShinhanDSProject/dart-insight/commit/20af75478968827fbfa6903754e279914da9b377) · [실패 및 이벤트 재발행](https://jaeya1006.github.io/portfolio/verification/index.html#notify-failure) |
| [DART Insight 인증](https://jaeya1006.github.io/portfolio/#auth) | 로그인 복구 중 겹친 토큰 갱신 요청이 정상 로그인을 끊는 문제를 해결했습니다. | [소셜 로그인](https://github.com/ShinhanDSProject/dart-insight/commit/35f8f4732805365d3771e6171208e854c0cbfc9b) · [중복 요청 수정](https://github.com/ShinhanDSProject/dart-insight/commit/3c21c6721a21413f097051f89f1312a66563cd3e) · [같은 테스트로 비교](https://jaeya1006.github.io/portfolio/verification/index.html#restore) |

## 근거 자료

- [신한 딜리버리 팀 저장소](https://github.com/ShinhanDSProject/shinhan-delivery)와 [DART Insight 팀 저장소](https://github.com/ShinhanDSProject/dart-insight)의 코드로 선별한 백엔드 테스트 53개를 H2와 MariaDB 환경에서 각각 실행했습니다.
- [실험 안내와 원자료](https://github.com/jaeya1006/portfolio/tree/main/verification)에 추가 테스트, SQL 실행 계획, 캐시 적중과 만료 직후의 측정 조건을 담았습니다. 실험은 로컬에서 진행했고 서비스 화면은 팀 코드에 예시 데이터를 넣어 재현했습니다.
- 두 프로젝트에서 Claude Code를 사용했습니다. 포트폴리오 제작과 프로젝트 종료 후 검증에는 Codex를 활용했습니다.

[jaeya1006@gmail.com](mailto:jaeya1006@gmail.com) · [GitHub](https://github.com/jaeya1006)
