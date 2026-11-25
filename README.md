# ABC-XYZ 적응형 재고 정책 + 몬테카를로 시뮬레이션

정보프로그래밍 팀 6 · 기반 논문: Zabraoui et al. (2026), Conversational AI for inventory analytics

## 흐름

M5 데이터 → 전처리 → ABC-XYZ 분류 → 품목별 정책 표 → 몬테카를로 시뮬레이션 → 단일 EOQ와 비교 · 민감도 분석

## 파일과 담당

데이터·분류 담당
- `src/data_prep.py` M5 전처리
- `src/classification.py` ABC, XYZ 분류
- `src/policy.py` 품목별 정책 파라미터 (EOQ·안전재고·재주문점 공식은 구현돼 있음)

시뮬레이션 담당
- `src/simulation.py` 몬테카를로 엔진 (규칙은 파일 상단 설명 참고)
- `src/whatif.py` what-if 비교

통합·실험 (건우)
- `config.py` 모든 가정값
- `src/schema.py` 두 사람이 주고받는 표 형식
- `src/experiments.py` 논문 5장 실험
- `main.py` 전체 실행

## 규칙

- 숫자는 코드에 직접 쓰지 말고 `config.py`에서 가져온다.
- `src/schema.py`의 표 형식을 바꿀 땐 둘이 같이 확인한다.
- 각자 자기 담당 파일만 고치고 main에 푸시한다.
- M5 원본은 `data/raw/`에 두고 깃에는 올리지 않는다.

## 실행

```
pip install -r requirements.txt
python main.py --mock     # 가짜 데이터로 시뮬레이션 확인
python main.py            # 실제 데이터
pytest                    # 테스트
```

시뮬레이션 담당은 `python main.py --mock`과 `pytest tests/test_simulation.py`가 통과하면 1차 완료.

## 데이터

Kaggle "M5 Forecasting - Accuracy"에서 `sales_train_evaluation.csv`, `calendar.csv`, `sell_prices.csv`를 받아 `data/raw/`에 넣는다.
