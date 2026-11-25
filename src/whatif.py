"""
[시뮬레이션 담당] what-if 분석 (논문 혁신 2).

조건(수요 배수, 리드타임 배수, 서비스 수준 등)을 바꿔서 다시 돌리고 기본 결과와 비교한다.
필요하면 이 함수를 감싸는 간단한 Streamlit 화면(app.py)을 따로 만든다.
"""

import pandas as pd


def run_whatif(policy_table: pd.DataFrame, demand_history: pd.DataFrame, demand_scale: float = 1.0,
               lead_time_scale: float = 1.0, service_level: dict | None = None,
               n_runs: int = 200) -> pd.DataFrame:
    """
    바뀐 조건으로 정책 표를 다시 계산·시뮬레이션하고 (demand_scale 은 수요 기록에 곱한다),
    그룹별 total_cost, fill_rate, stockout_days 를 기본 조건과 나란히 돌려준다.
    """
    # TODO
    raise NotImplementedError
