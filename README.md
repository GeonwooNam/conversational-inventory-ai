# ABC-XYZ 적응형 재고 정책 + 몬테카를로 시뮬레이션

정보프로그래밍(Advanced Programming, Prof. Mitali Sarkar) 팀 6 기말 프로젝트
기반 논문: Zabraoui et al. (2026), "Conversational AI for inventory analytics: Leveraging large language models in supply chain management", Computers & Industrial Engineering

## 무엇을 하나

기반 논문의 EOQ 모듈은 모든 품목에 같은 EOQ 공식 하나를 쓰고, 수요와 리드타임이 일정하다고 가정한다. 이걸 두 방향으로 확장한다.

1. ABC-XYZ 기반 적응형 정책 선택: 매출 비중(ABC)과 수요 변동성(XYZ)으로 품목을 9개 그룹으로 나누고, 그룹마다 다른 재고 정책을 쓴다.
2. 몬테카를로 what-if 분석: 수요와 리드타임을 랜덤으로 두고 여러 번 시뮬레이션해서 정책별 비용, 품절, 서비스 수준을 비교한다.

핵심 실험은 "모든 품목에 단일 EOQ"(기준 모델)와 "ABC-XYZ 적응형 정책"(제안 방식)을 같은 시뮬레이션 환경에서 비교하고, 가정값을 바꿔 가며 결론이 유지되는지(민감도 분석) 보는 것이다.

```
M5 데이터 → 전처리 → ABC-XYZ 분류 → 품목별 정책 표 → 몬테카를로 시뮬레이션 → 단일 EOQ와 비교 · 민감도 분석
```

## 일정

| 날짜 | 목표 |
|---|---|
| 11/27 | 기본 비교 결과 (제안 vs 기준) |
| 11/28 | 민감도 분석, 결과 표·그림 |
| 11/30 | 코드·논문·PPT 제출 |
| 12/2 | 발표 |

시간이 짧으니 완벽한 구조보다 정확하게 돌아가는 단순한 코드를 우선한다.

## 파일과 담당

코드는 두 명이 나눠 맡는다. 논문은 다른 팀원 세 명이 쓴다.

덩어리 1, 데이터·분류
- `src/data_prep.py` M5 전처리
- `src/classification.py` ABC, XYZ 분류
- `src/policy.py` 품목별 정책 파라미터 (EOQ·안전재고·재주문점 공식은 구현돼 있음)

덩어리 2, 시뮬레이션
- `src/simulation.py` 몬테카를로 엔진 (규칙은 파일 상단 설명 참고)
- `src/whatif.py` what-if 비교

통합·실험 (건우, + 위 두 덩어리 중 남는 쪽)
- `config.py` 모든 가정값
- `src/schema.py` 두 사람이 주고받는 표 형식
- `src/experiments.py` 논문 5장 실험
- `main.py` 전체 실행

각자 자기 담당 파일만 고친다. 담당 밖 파일을 고쳐야 할 것 같으면 고치기 전에 먼저 말한다.

## 규칙

1. 숫자(비용, 리드타임, 서비스 수준, 분류 기준, 반복 횟수 등)는 코드에 직접 쓰지 않고 전부 `config.py`에서 가져온다. 새 가정값이 필요하면 `config.py`에 추가하자고 말한다.
2. `src/schema.py`의 표 형식(정책 표, 결과 표)은 두 사람 사이의 약속이다. 컬럼을 추가·삭제·이름변경할 땐 둘이 같이 확인한다.
3. 함수 이름과 인자, 반환 형식은 이미 만들어진 틀(docstring)을 따른다. 바꿔야 하면 이유를 먼저 말한다.
4. 시뮬레이션은 `config.SIMULATION`의 규칙을 따른다. 하루 단위, 재주문 판단은 재고 포지션(창고 재고 + 오고 있는 물량) 기준, 품절은 판매 손실.
5. 작업이 끝나면 `pytest`와 `python main.py --mock`이 통과하는지 확인한다.
6. 결과가 이상해 보이면(품절률 0이나 100%, 비용이 음수, 기준 모델과 차이가 비현실적으로 큼 등) 그냥 넘기지 말고 공유한다. 에러 없이 틀린 결과가 제일 위험하다.
7. 새 라이브러리는 꼭 필요할 때만 추가하고 `requirements.txt`에 적는다. 기본은 numpy, pandas, scipy, matplotlib.
8. 주석과 설명은 한국어로 쓴다. 논문 담당 팀원이 코드를 보고 방법론을 쓸 수 있게, 공식이나 규칙이 들어가는 곳에는 짧게 설명을 단다.

## 이미 되어 있는 것

- `config.py`: 가정값 전부 (현재 값은 팀 합의 전 임시값)
- `src/schema.py`: 정책 표·결과 표 형식과 검사 함수
- `src/policy.py`: EOQ, 안전재고, 재주문점 공식, 품목 한 줄 만들기, 단일 EOQ 기준 모델
- `src/mock.py`: 가짜 정책 표 (시뮬레이션 담당이 데이터 없이 먼저 작업할 때 사용)
- `tests/test_schema.py`: 통과
- `tests/test_simulation.py`: 엔진 검증용. 엔진이 구현되면 skip이 풀린다.

## 해야 할 것

덩어리 1, 데이터·분류
- `data_prep.py`: M5 원본(sales_train_evaluation.csv, calendar.csv, sell_prices.csv)을 읽고, config의 매장·카테고리만 골라 품목별 일별 판매로 바꾸고, 주별 가격을 붙여 매출을 계산하고, 품목별 요약(item_id, unit_price, demand_mean, demand_std, revenue_total)을 만든다. M5는 날짜가 열로 펼쳐진 넓은 형식이라 melt가 필요하다.
- `classification.py`: 매출 누적 비중으로 ABC, 주별 판매량 변동계수로 XYZ.
- `policy.py`의 `build_policy_table()`은 이미 동작한다. 분류 결과만 넘기면 된다.
- 같이 정할 것: 가격이 없는 주, 판매량이 전부 0인 품목 처리.

덩어리 2, 시뮬레이션
- `simulation.py`: 파일 상단 설명의 하루 처리 순서와 정책별 주문 규칙대로 구현한다. 리드타임이 랜덤이라 주문이 여러 건 동시에 걸려 있을 수 있으니 도착 예정 목록으로 관리한다.
- 1차 완료 기준: `pytest tests/test_simulation.py` 통과. 특히 수요·리드타임 고정 + 안전재고 0인 EOQ에서 주문비+보관비가 EOQ 공식 총비용과 10% 안에서 맞아야 한다.
- `whatif.py`: 조건을 바꿔 다시 돌리고 기본 조건과 그룹별로 나란히 비교. 시간이 남으면 Streamlit 화면.

통합·실험
- `experiments.py`: 분류 요약(논문 5.1), 제안 vs 기준 비교(5.2), 민감도 분석(5.3). 결과는 `results/`에 csv와 그림으로 저장한다.

## 실행

```
pip install -r requirements.txt
python main.py --mock   # 가짜 데이터로 확인
python main.py          # 실제 데이터 (data/raw/ 에 M5 필요)
pytest
```

## 데이터

Kaggle "M5 Forecasting - Accuracy"에서 `sales_train_evaluation.csv`, `calendar.csv`, `sell_prices.csv`를 받아 `data/raw/`에 넣는다.

## 깃

- 기본은 main에 바로 푸시한다. 대신 자기 담당 파일만 고친다.
- 푸시 전에 `git pull`로 상대 변경을 먼저 받는다.
- 파일을 덮어쓸까 걱정되는 큰 변경이면 백업 브랜치를 따로 파서(예: `backup/날짜-내용`) 거기에 먼저 올리고, 확인한 뒤 main에 합친다.
- M5 원본과 `results/`는 깃에 올리지 않는다 (.gitignore에 있음).
- 커밋 메시지는 한국어로 짧게, 무엇을 했는지만.
