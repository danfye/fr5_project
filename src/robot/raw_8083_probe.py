import socket
import time

from akai_fr_xmlrpc.fr_status import RobotStatusPkg


ROBOT_IP = "192.168.58.2"
ROBOT_PORT = 8083
SOCKET_TIMEOUT = 2.0
MAX_FRAMES = 5


def recv_exact(sock: socket.socket, n: int) -> bytes:
    data = b""
    while len(data) < n:
        chunk = sock.recv(n - len(data))
        if not chunk:
            raise ConnectionError("连接已关闭，未接收到完整数据帧。")
        data += chunk
    return data


def find_frame_header(sock: socket.socket) -> bytes:
    while True:
        byte1 = recv_exact(sock, 1)
        if byte1[0] != 0x5A:
            continue
        byte2 = recv_exact(sock, 1)
        if byte2[0] == 0x5A:
            return b"\x5A\x5A"


def recv_one_frame(sock: socket.socket):
    header = find_frame_header(sock)
    frame_cnt = recv_exact(sock, 1)
    len_bytes = recv_exact(sock, 2)
    data_len = int.from_bytes(len_bytes, "little")
    payload = recv_exact(sock, data_len)
    checksum = recv_exact(sock, 1)[0]

    checksum_calculated = sum(header + frame_cnt + len_bytes + payload) & 0xFF
    checksum_ok = checksum_calculated == checksum
    return frame_cnt[0], data_len, payload, checksum_ok


def main():
    print(f"准备连接 {ROBOT_IP}:{ROBOT_PORT}", flush=True)
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(SOCKET_TIMEOUT)
    sock.connect((ROBOT_IP, ROBOT_PORT))
    print("TCP 连接成功", flush=True)

    try:
        for index in range(1, MAX_FRAMES + 1):
            start_t = time.perf_counter()
            frame_cnt, data_len, payload, checksum_ok = recv_one_frame(sock)
            elapsed = time.perf_counter() - start_t

            pkg = RobotStatusPkg.from_bytes(payload)
            joint_pos = list(pkg.jt_cur_pos)
            joint_tor = list(pkg.jt_cur_tor)

            print(f"\n第 {index} 帧", flush=True)
            print(f"frame_count = {frame_cnt}", flush=True)
            print(f"data_len = {data_len}", flush=True)
            print(f"checksum_ok = {checksum_ok}", flush=True)
            print(f"recv_elapsed_s = {elapsed:.6f}", flush=True)
            print(f"joint_pos_rad = {joint_pos}", flush=True)
            print(f"joint_torque_nm = {joint_tor}", flush=True)
    finally:
        sock.close()
        print("TCP 连接已关闭", flush=True)


if __name__ == "__main__":
    main()
