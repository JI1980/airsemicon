from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, Any, List, Tuple

import time
import random

# --- SiLA2 클라이언트 import -----------------------------------------
# 여기는 *반드시* 실제 codegen 결과에 맞게 수정해야 함.
# 예시:
#   from perovline_sila2_pkg.client import PerovskiteLineControlClient
#
# 여기서는 템플릿 목적으로 가짜 클래스를 정의해 둠.
try:
    from perovline_sila2_pkg.client import PerovskiteLineControlClient
except ImportError:
    PerovskiteLineControlClient = None  # 템플릿용 placeholder


# --- (선택) DB 연결: ChemOS2.0-simulation/dblogin.py 사용 -------------
USE_DB = False
if USE_DB:
    import psycopg2
    from dblogin import get_login


# ----------------------------------------------------------------------
# 1. Perovskite 라인 SiLA2 클라이언트 래퍼
# ----------------------------------------------------------------------


@dataclass
class PerovskiteLineClient:
    """
    Perovskite 자동화 라인에 대한 SiLA2 클라이언트 래퍼.

    실제로는 sila2-codegen이 만든 PerovskiteLineControlClient(가칭)를
    내부에서 사용하게 된다.
    """

    host: str = "127.0.0.1"
    port: int = 65002
    insecure: bool = True

    def __post_init__(self):
        if PerovskiteLineControlClient is None:
            raise RuntimeError(
                "PerovskiteLineControlClient import 실패: "
                "sila2-codegen으로 생성된 패키지 이름과 import 경로를 확인하세요."
            )
        # 여기서 실제 SiLA2 클라이언트 인스턴스 생성
        self.client = PerovskiteLineControlClient(
            ip_address=self.host,
            port=self.port,
            insecure=self.insecure,
        )

    # 아래 메서드들은 실제 .sila XML에서 정의한 Command/Property 이름에 맞춰 수정해야 함.

    def run_process(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """
        한 번의 공정을 실행하는 high-level 메서드.

        예: SiLA Command 이름이 RunProcess라면
            self.client.RunProcess(params=...) 형태일 수 있음.
        """

        # (예시) recipe / spin / anneal 등의 파라미터를 SiLA Command 인자에 매핑
        # 실제 코드에서는 signature에 맞게 unpack 해야 함.
        print("[PerovLine] RunProcess 호출:", params)

        # --- (1) 공정 시작 Command 호출 (이름은 예시) ---
        # c = self.client.RunProcess(
        #     recipe_id=params["recipe_id"],
        #     spin_speed=params["spin_speed"],
        #     spin_time=params["spin_time"],
        #     anneal_temp=params["anneal_temp"],
        #     anneal_time=params["anneal_time"],
        # )
        #
        # --- (2) Command 완료까지 기다리기 ---
        # c.wait_until_done()  # codegen된 API 에 따라 이름 다를 수 있음

        # --- (3) status / 로그 / 결과 요약 가져오기 ---
        # status = self.client.GetStatus()
        # return status.to_dict()  # 실제 타입에 맞춰 변환

        # 템플릿에서는 그냥 딜레이만 주고 가짜 status 반환
        time.sleep(2.0)
        return {"status": "completed", "error": None}

    def get_status(self) -> Dict[str, Any]:
        """
        현재 라인 상태를 읽어오는 메서드.
        실제 구현에서는 SiLA Property/Command에 맞게 작성.
        """
        # 예시:
        # s = self.client.GetStatus()
        # return s.to_dict()
        return {"dummy": True}


# ----------------------------------------------------------------------
# 2. 간단한 플래너 (Active Learning / BO 흉내)
# ----------------------------------------------------------------------


@dataclass
class SimplePlanner:
    """
    매우 간단한 random-search 기반 플래너.
    실제로는 Olympus / BoTorch 등을 여기서 호출하면 된다.
    """

    bounds: Dict[str, Tuple[float, float]]

    history_X: List[Dict[str, float]] = None
    history_y: List[float] = None

    def __post_init__(self):
        self.history_X = []
        self.history_y = []

    def suggest(self) -> Dict[str, float]:
        """다음 실험 파라미터 제안 (여기서는 그냥 uniform random)."""
        params = {}
        for k, (lo, hi) in self.bounds.items():
            params[k] = random.uniform(lo, hi)
        return params

    def update(self, x: Dict[str, float], y: float):
        """실험 결과를 받아서 히스토리에 저장."""
        self.history_X.append(x)
        self.history_y.append(y)


# ----------------------------------------------------------------------
# 3. (선택) DB 유틸 – ChemOS2.0-simulation 구조에 맞게 확장 가능
# ----------------------------------------------------------------------


class ExperimentDB:
    """필요하면 ChemOS2.0-simulation/dblogin.py 기반으로 DB 연동."""

    def __init__(self):
        if not USE_DB:
            self.conn = None
            self.cur = None
            return

        dbname, dbuser, dbpass = get_login()
        self.conn = psycopg2.connect(dbname=dbname, user=dbuser, password=dbpass)
        self.cur = self.conn.cursor()

    def insert_job(self, params: Dict[str, Any]) -> int:
        """
        experiments 테이블에 job 레코드 추가하고 job_id 반환.
        실제 스키마에 맞게 SQL 수정 필요.
        """
        if not USE_DB:
            # DB 안 쓰는 경우, 그냥 가짜 job_id
            return random.randint(1, 1_000_000)

        self.cur.execute(
            """
            INSERT INTO experiments (params_json, status)
            VALUES (%s, %s)
            RETURNING id
            """,
            (json.dumps(params), "queued"),
        )
        job_id = self.cur.fetchone()[0]
        self.conn.commit()
        return job_id

    def update_result(self, job_id: int, result: float):
        """
        results 테이블에 결과 기록.
        실제 스키마에 맞춰 수정 필요.
        """
        if not USE_DB:
            return
        self.cur.execute(
            """
            INSERT INTO results (experiment_id, objective)
            VALUES (%s, %s)
            """,
            (job_id, result),
        )
        self.conn.commit()


# ----------------------------------------------------------------------
# 4. 한 번의 실험 실행 루틴
# ----------------------------------------------------------------------


def fake_objective(params: Dict[str, float]) -> float:
    """
    실제로는 JV 측정 등에서 얻은 PCE를 계산해야 하지만,
    여기서는 구조 설명을 위해 간단한 2D Gaussian을 목적함수로 사용.
    """
    import math

    spin_speed = params["spin_speed"]
    solvent_ratio = params["solvent_ratio"]

    # optimum: (spin_speed, solvent_ratio) ~ (3000, 0.6)
    val = math.exp(
        -((spin_speed - 3000.0) ** 2) / (2 * 800.0**2)
        - ((solvent_ratio - 0.6) ** 2) / (2 * 0.1**2)
    )
    return float(val)


def run_single_experiment(
    perov_client: PerovskiteLineClient,
    db: ExperimentDB,
    params: Dict[str, float],
) -> float:
    """
    한 번의 실험 전체를 오케스트레이션:
      1) DB에 job 기록
      2) SiLA2 PerovskiteLine 서버에 공정 실행 요청
      3) (옵션) 상태 모니터링
      4) 측정 결과로부터 objective 계산 (여기선 fake_objective)
      5) DB에 결과 기록
    """
    print("\n===== NEW EXPERIMENT =====")
    print("params:", params)

    # 1) job 입력을 DB에 기록
    job_id = db.insert_job(params)
    print(f"[DB] job_id = {job_id}")

    # 2) Perovskite 라인에 공정 실행 요청
    status = perov_client.run_process(params)
    print("[PerovLine] run_process status:", status)

    # 3) (옵션) 여기서 perov_client.get_status()를 주기적으로 호출해도 됨

    # 4) 측정 → objective 계산 (여기서는 가짜 함수)
    objective = fake_objective(params)
    print(f"[RESULT] objective = {objective:.4f}")

    # 5) DB 기록
    db.update_result(job_id, objective)

    return objective


# ----------------------------------------------------------------------
# 5. 메인 BO/AL 루프
# ----------------------------------------------------------------------


def main(
    n_init: int = 3,
    n_iter: int = 10,
):
    # 1) Perovskite 라인 SiLA2 클라이언트 생성
    perov_client = PerovskiteLineClient(
        host="127.0.0.1",
        port=65002,   # start_server.py에서 perovline_sila2_pkg가 뜨는 포트와 맞춰야 함
        insecure=True,
    )

    # 2) 플래너 초기화 (여기선 random)
    planner = SimplePlanner(
        bounds={
            "spin_speed": (1000.0, 5000.0),
            "solvent_ratio": (0.0, 1.0),
        }
    )

    # 3) (선택) DB 핸들
    db = ExperimentDB()

    # 4) 초기 탐색 + BO 루프
    X_hist: List[Dict[str, float]] = []
    y_hist: List[float] = []

    # 초기 랜덤 n_init 회
    for i in range(n_init):
        print(f"\n### Initial experiment {i+1}/{n_init}")
        x = planner.suggest()
        y = run_single_experiment(perov_client, db, x)
        planner.update(x, y)
        X_hist.append(x)
        y_hist.append(y)

    # BO/AL 루프 n_iter 회
    for i in range(n_iter):
        print(f"\n### BO experiment {i+1}/{n_iter}")
        x = planner.suggest()  # 나중에는 여기서 GP 기반 suggest로 교체
        y = run_single_experiment(perov_client, db, x)
        planner.update(x, y)
        X_hist.append(x)
        y_hist.append(y)

    # 최종 best 출력
    best_idx = max(range(len(y_hist)), key=lambda k: y_hist[k])
    print("\n===== DONE =====")
    print("best params:", X_hist[best_idx])
    print("best objective:", y_hist[best_idx])


if __name__ == "__main__":
    main()

