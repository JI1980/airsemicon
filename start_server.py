# start_server.py
#
# 역할:
#   - Perovskite 자동화 라인용 SiLA2 서버 패키지(perovline_sila2_pkg)를 실행
#   - (옵션) line_hw 상태를 주기적으로 폴링해서 로그 파일에 남김
#
# start_server.py (Chemspeed 예제)와 같은 “런처” 역할을 한다.

import subprocess
from pathlib import Path
import threading
import os
import shutil
import time
import json

from line_hw import read_status  # 우리가 만든 Modbus 드라이버 모듈

#######################################
# SIMULATION MODE - SET THIS VARIABLE #
#######################################

SIMULATION = True

############################################################
# DEFINITION OF PATHS TO INSTRUMENTS AND IMPORTANT FOLDERS #
############################################################

# CONTROLLER:
#   - 실제 장비에 명령 파일을 떨어뜨리거나, 로그 디렉토리로 쓸 수 있는 위치
#   - 필요 없으면 단순히 Path(__file__).parent 정도로만 써도 됨.
if SIMULATION:
    CONTROLLER: Path = Path(__file__).parent
else:
    # 실제 장비 PC의 공유 폴더 등으로 변경
    CONTROLLER: Path = Path(r"\\PerovLinePC\Users\Operator\Desktop\Commands")

# OUTPUT:
#   - 라인 상태/로그/결과 파일을 모아둘 상위 폴더
OUTPUT: Path = Path("perovline_output")

STATUS_DIR: Path = OUTPUT / "Status"
LOG_DIR: Path = OUTPUT / "Logs"

# 디렉토리 생성
for p in [OUTPUT, STATUS_DIR, LOG_DIR]:
    p.mkdir(parents=True, exist_ok=True)

# (선택) 기존 Status/Logs 정리 – 필요 없으면 제거 가능
for root, dirs, files in os.walk(STATUS_DIR):
    for f in files:
        os.unlink(os.path.join(root, f))
    for d in dirs:
        shutil.rmtree(os.path.join(root, d))

#######################################################
# START SILA2 SERVER PACKAGE FOR PEROVSKITE LINE LAB  #
#######################################################

# sila2-codegen 으로 만든 패키지 이름을 사용
#   ex) sila2-codegen new-package -d perovline_sila2_pkg ...
#
# perovline_sila2_pkg 를 module 로 실행하면
#   → __main__.py 에서 SiLA2 서버가 뜨는 구조 (sila2 공식 문서 패턴)
#
# 참고: python -m my_sila2_package --ip-address 127.0.0.1 --port 50052 --insecure
#       (sila2 docs의 예시와 동일 구조) 

SERVER_IP = "127.0.0.1"
SERVER_PORT = 65002  # Chemspeed 65001과 안 겹치게 다른 포트 사용

server_cmd = (
    f"python -m perovline_sila2_pkg "
    f"--ip-address {SERVER_IP} -p {SERVER_PORT} --insecure"
)

# stdout을 LOG로 남기고 싶으면 파일로 리다이렉트해도 됨
server_proc = subprocess.Popen(
    server_cmd,
    shell=True,
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
)

############################################
# OPTIONAL: STATUS POLLER (line_hw 사용)   #
############################################

def status_poller_loop(poll_interval: float = 1.0):
    """
    line_hw.read_status()를 주기적으로 호출해서
    perovline_output/Status/last_status.json 에 저장.
    (SiLA2 구현에서 status를 직접 호출해도 되지만,
    외부 디버깅/모니터링용으로 유용할 수 있음.)
    """
    status_file = STATUS_DIR / "last_status.json"
    while True:
        try:
            status = read_status()  # Modbus에서 상태 읽기
            payload = {
                "timestamp": time.time(),
                "status": status,
            }
            with open(status_file, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2, ensure_ascii=False)
        except Exception as e:
            # 너무 시끄럽지 않게 간단히만 기록
            err_file = LOG_DIR / "status_poller_errors.log"
            with open(err_file, "a", encoding="utf-8") as f:
                f.write(f"[{time.ctime()}] {repr(e)}\n")

        time.sleep(poll_interval)


# 백그라운드에서 상태 폴링 시작
status_thread = threading.Thread(target=status_poller_loop, daemon=True)
status_thread.start()

###########################################
# MAIN LOOP – 여기서는 단순히 서버 유지    #
###########################################

def main():
    print(
        f"Perovskite SiLA2 server started on {SERVER_IP}:{SERVER_PORT} "
        f"(simulation={SIMULATION})"
    )
    try:
        # 서버 프로세스가 살아 있는 동안 기다림
        server_proc.wait()
    finally:
        print("Perovskite SiLA2 server process exited.")

if __name__ == "__main__":
    main()

