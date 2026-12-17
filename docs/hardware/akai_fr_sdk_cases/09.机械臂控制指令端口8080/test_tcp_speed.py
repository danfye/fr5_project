import socket
import time


# 创建一个TCP套接字
client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

# 服务器的IP地址和端口号
# 注：机械臂的控制端口是8080
server_address = ('192.168.58.2', 8080)   
# 尝试连接服务器
client_socket.connect(server_address)

def is_socket_connected(client_socket):
    '''判断Socket是否连接'''
    try:
        # 尝试发送空数据
        client_socket.send(b'')
        return True
    except (ConnectionResetError, BrokenPipeError, OSError):
        return False

if is_socket_connected(client_socket):
    print("Socket保持连接")
else:
    print("Socket已断开连接")

# 优化后的socket配置
# 增大缓冲区大小
client_socket.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 1024)
client_socket.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1024)

# 禁用Nagle算法（保持不变）
client_socket.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

# 设置为阻塞模式
client_socket.setblocking(True)
# 适当增加超时时间
client_socket.settimeout(0.05)  # 改为50ms

# 设置为非阻塞模式
# client_socket.setblocking(False)

def clear_socket_buffer_optimized(client_socket):
    '''优化版本的缓冲区清理'''
    # 保存当前超时设置
    original_timeout = client_socket.gettimeout()
    
    try:
        # 设置很短的超时，而不是切换阻塞模式
        client_socket.settimeout(0.001)
        while True:
            data = client_socket.recv(4096)
            if not data:
                break
    except socket.timeout:
        # 超时说明没有更多数据
        pass
    finally:
        # 恢复原始超时设置
        client_socket.settimeout(original_timeout)

def recv_frame_v1(client_socket, is_debug=False):
    '''接收回传数据 
    只接收， 不管具体通信协议
    '''
    try:
        # 接收服务器的响应
        response = client_socket.recv(1024).decode()
        if is_debug:
            print("接收到服务端(机械臂运动控制器)的反馈数据: ")
            print(response)
        return True, response
    except socket.timeout:
        # 阻塞模式下，超时处理
        if is_debug:
            print("[WARN]阻塞模式, 等待超时, 没有数据传输")
    except BlockingIOError:
        # 非阻塞模式下， 没有数据的异常处理
        if is_debug:
            print("[WARN] 非阻塞模式, 当前没有数据读入")
    return False, None


def test_send_recv1_optimized(is_debug=False):
    '''优化版本：移除缓冲区清理'''
    # 注释掉缓冲区清理，因为每次通信都清理开销太大
    # clear_socket_buffer(client_socket)

    # 通过Socket 发送命令字符串
    cmd_str = "/f/bIII52III377III18IIIGetActualTCPPose()III/b/f"
    if is_debug:
        print(f"给客户端发送请求数据: \n{cmd_str}")
    client_socket.sendall(cmd_str.encode())    

    # 接收Socket数据
    ret, response_str = recv_frame_v1(client_socket, is_debug=is_debug)
    return ret

test_send_recv1_optimized(is_debug=True)


def test_socket_speed(test_func, n_repeat=1000):
    '''测试Socket通信速度'''    
    # 记录开始时间
    start_time = time.perf_counter()

    # 成功次数
    success_cnt = 0
    for i in range(n_repeat):
        ret = test_func(is_debug=False)
        if ret:
            success_cnt += 1
    end_time = time.perf_counter()


    # 计算耗时
    elapsed_time = end_time - start_time
    
    # 测试每个周期的耗时
    period_ms = elapsed_time/n_repeat*1000.0
    
    print(f"数据发送次数: {n_repeat} 成功次数: {success_cnt} 失败率: {(n_repeat - success_cnt)/n_repeat*100.0:.3f} %")
    print(f"数据收发一次，平均耗时:  {period_ms:.6f} ms")
    return period_ms

# 测试收发一次耗时
test_socket_speed(test_send_recv1_optimized)