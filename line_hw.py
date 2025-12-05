
from typing import Dict, Any
from time import sleep
import logging

from pymodbus.client import ModbusTcpClient

# ----------------------------------------------------------------------
# 기본 설정
# ----------------------------------------------------------------------

PLC_HOST = "192.168.0.5"
PLC_PORT = 502

AUTO_MANUAL_REG = 501    # auto/manual
START_REG = 502          # start flag
STOP_REG = 503           # stop flag
RESET_REG = 504          # reset pulse

STATUS_BASE_REG = 128    # D1000
STATUS_REG_COUNT = 22    # 128~149

ON = 1
OFF = 0

logger = logging.getLogger(__name__)
if not logger.handlers:
    # 간단한 기본 로깅 설정 (필요하면 상위 앱에서 다시 설정 가능)
    logging.basicConfig(
        level=logging.INFO,
        format="[%(asctime)s] [%(levelname)s] %(name)s: %(message)s",
    )

# ----------------------------------------------------------------------
# 내부 유틸
# ----------------------------------------------------------------------


def _make_client() -> ModbusTcpClient:
    """새 Modbus TCP 클라이언트 생성 (연결은 호출하는 쪽에서)."""
    return ModbusTcpClient(PLC_HOST, PLC_PORT)


def _ensure_connected(client: ModbusTcpClient) -> bool:
    """PLC 연결 시도 후 성공 여부 반환."""
    if client.connect():
        return True
    logger.error("PLC 연결 실패 (host=%s, port=%s)", PLC_HOST, PLC_PORT)
    return False


# ----------------------------------------------------------------------
# 공개 API 함수들
# ----------------------------------------------------------------------


def set_auto_mode(timeout_s: float = 5.0, poll_interval: float = 0.1) -> bool:
    """
    PLC의 auto/manual 레지스터(AUTO_MANUAL_REG)를 ON으로 설정하여
    자동 모드로 전환한다.

    성공하면 True, 타임아웃/에러 시 False를 반환.
    """
    client = _make_client()
    if not _ensure_connected(client):
        return False

    try:
        logger.info("자동 모드 전환 시도 (reg=%d)", AUTO_MANUAL_REG)
        client.write_registers(AUTO_MANUAL_REG, ON)

        elapsed = 0.0
        while elapsed < timeout_s:
            rr = client.read_holding_registers(AUTO_MANUAL_REG, 1)
            if rr and (not rr.isError()):
                val = rr.registers[0]
                if val == ON:
                    logger.info("자동 모드 전환 완료 (value=%d)", val)
                    return True
            sleep(poll_interval)
            elapsed += poll_interval

        logger.error("자동 모드 전환 타임아웃")
        return False

    finally:
        client.close()


def start_operation(timeout_s: float = 5.0, poll_interval: float = 0.1) -> bool:
    """
    장비/라인 시작:
      - START_REG = ON
      - STOP_REG  = OFF

    두 레지스터 값이 기대값에 도달하면 True, 아니면 False.
    """
    client = _make_client()
    if not _ensure_connected(client):
        return False

    try:
        logger.info("장비 시작 플래그 설정 (start=%d, stop=%d)", START_REG, STOP_REG)
        client.write_registers(START_REG, ON)
        client.write_registers(STOP_REG, OFF)

        elapsed = 0.0
        while elapsed < timeout_s:
            rr_start = client.read_holding_registers(START_REG, 1)
            rr_stop = client.read_holding_registers(STOP_REG, 1)

            if rr_start and rr_stop and (not rr_start.isError()) and (not rr_stop.isError()):
                v_start = rr_start.registers[0]
                v_stop = rr_stop.registers[0]

                if v_start == ON and v_stop == OFF:
                    logger.info(
                        "장비 시작 상태 확인 완료 (start=%d, stop=%d)", v_start, v_stop
                    )
                    return True

            sleep(poll_interval)
            elapsed += poll_interval

        logger.error("장비 시작 타임아웃")
        return False

    finally:
        client.close()


def stop_operation(timeout_s: float = 5.0, poll_interval: float = 0.1) -> bool:
    """
    장비/라인 정지:
      - START_REG = OFF
      - STOP_REG  = ON

    두 레지스터 값이 기대값에 도달하면 True, 아니면 False.
    """
    client = _make_client()
    if not _ensure_connected(client):
        return False

    try:
        logger.info("장비 정지 플래그 설정 (start=%d, stop=%d)", START_REG, STOP_REG)
        client.write_registers(START_REG, OFF)
        client.write_registers(STOP_REG, ON)

        elapsed = 0.0
        while elapsed < timeout_s:
            rr_start = client.read_holding_registers(START_REG, 1)
            rr_stop = client.read_holding_registers(STOP_REG, 1)

            if rr_start and rr_stop and (not rr_start.isError()) and (not rr_stop.isError()):
                v_start = rr_start.registers[0]
                v_stop = rr_stop.registers[0]

                if v_start == OFF and v_stop == ON:
                    logger.info(
                        "장비 정지 상태 확인 완료 (start=%d, stop=%d)", v_start, v_stop
                    )
                    return True

            sleep(poll_interval)
            elapsed += poll_interval

        logger.error("장비 정지 타임아웃")
        return False

    finally:
        client.close()


def reset_all(
    pulse_wait_s: float = 0.5,
    confirm_wait_s: float = 3.0,
    poll_interval: float = 0.1,
) -> bool:
    """
    전체 장비 리셋:
      - RESET_REG 에 ON을 쓰면 PLC가 1초 내외로 자동 OFF.
      - reset pulse 이후, 일정 시간(confirm_wait_s) 동안 OFF로 내려가는지 확인.

    성공하면 True, 실패/타임아웃이면 False.
    """
    client = _make_client()
    if not _ensure_connected(client):
        return False

    try:
        logger.info("전체 리셋 펄스 전송 (reg=%d)", RESET_REG)
        client.write_registers(RESET_REG, ON)

        # pulse 유지 후 상태 확인
        sleep(pulse_wait_s)
        rr = client.read_holding_registers(RESET_REG, 1)
        if not rr or rr.isError():
            logger.error("RESET_REG 읽기 실패 (pulse 이후)")
            return False
        logger.info("reset_status (after pulse) = %d", rr.registers[0])

        # OFF로 내려가는지 확인
        elapsed = 0.0
        while elapsed < confirm_wait_s:
            rr = client.read_holding_registers(RESET_REG, 1)
            if rr and (not rr.isError()):
                val = rr.registers[0]
                if val == OFF:
                    logger.info("reset_status (confirmed OFF) = %d", val)
                    return True
            sleep(poll_interval)
            elapsed += poll_interval

        logger.error("RESET_REG가 OFF로 내려가지 않음 (타임아웃)")
        return False

    finally:
        client.close()


def read_status() -> Dict[str, Any]:
    """
    상태 레지스터(STATUS_BASE_REG ~ STATUS_BASE_REG+STATUS_REG_COUNT-1)를 읽어서
    dict 형태로 반환.

    기존 코드에서 사용하던 주요 필드:
      - D1000 (LOADIGN)
      - SPINCOATER (D1000+16)
      - ROBOT (D1000+17)
      - RECIPE_D1100~D1103 (D1000+18~21) 등
    """
    client = _make_client()
    if not _ensure_connected(client):
        raise RuntimeError("PLC 연결 실패 (read_status)")

    try:
        rr = client.read_holding_registers(STATUS_BASE_REG, STATUS_REG_COUNT)
        if not rr or rr.isError():
            raise RuntimeError(f"Modbus read error for status block: {rr}")

        regs = rr.registers  # 길이 STATUS_REG_COUNT 리스트

        def r(addr: int) -> int:
            idx = addr - STATUS_BASE_REG
            return regs[idx]

        status: Dict[str, Any] = {
            # D1000~D1015 그대로 유지 (필요시 의미 이름 붙여도 됨)
            "D1000": r(128),
            "D1001": r(129),
            "D1002": r(130),
            "D1003": r(131),
            "D1004": r(132),
            "D1005": r(133),
            "D1006": r(134),
            "D1007": r(135),
            "D1008": r(136),
            "D1009": r(137),
            "D1010": r(138),
            "D1011": r(139),
            "D1012": r(140),
            "D1013": r(141),
            "D1014": r(142),
            "D1015": r(143),

            # 주석에 있던 의미 있는 이름들
            "LOADIGN": r(128),
            "SPINCOATER": r(144),
            "ROBOT": r(145),

            # recipe 관련 (D1100 ~ D1103 정도로 보임)
            "RECIPE_D1100": r(146),
            "RECIPE_D1101": r(147),
            "RECIPE_D1102": r(148),
            "RECIPE_D1103": r(149),
        }

        return status

    finally:
        client.close()

