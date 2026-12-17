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

# 禁用Nagle算法
client_socket.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

# 设置为阻塞模式
client_socket.setblocking(True)
# 设置较长的超时时间作为保险
client_socket.settimeout(0.05)  # 1秒超时，作为异常情况的保险

def recv_frame_precise_v1(client_socket, is_debug=False):
    '''基于协议帧结构的精确接收
    帧格式: /f/b...数据.../b/f
    '''
    try:
        buffer = b''
        frame_end = b'/b/f'
        end_len = len(frame_end)
        
        while True:
            # 小块接收提高效率
            chunk = client_socket.recv(64)
            if not chunk:
                break
                
            buffer += chunk
            
            # 检查缓冲区末尾是否包含帧尾标志
            if len(buffer) >= end_len and buffer[-end_len:] == frame_end:
                response = buffer.decode()
                if is_debug:
                    print("接收到服务端(机械臂运动控制器)的反馈数据: ")
                    print(response)
                return True, response
                
    except socket.timeout:
        if is_debug:
            print("[WARN]接收超时")
    except Exception as e:
        if is_debug:
            print(f"[ERROR]接收异常: {e}")
    
    return False, None

# def recv_frame_precise_v2(client_socket, is_debug=False):
#     '''优化版本：逐字节精确接收 v2'''
#     try:
#         buffer = b''
#         frame_end = b'/b/f'
#         end_len = len(frame_end)
        
#         while True:
#             # 逐字节接收，避免等待
#             byte_data = client_socket.recv(1)
#             if not byte_data:
#                 break
                
#             buffer += byte_data
            
#             # 检查是否接收到完整帧尾
#             if len(buffer) >= end_len and buffer.endswith(frame_end):
#                 response = buffer.decode()
#                 if is_debug:
#                     print("接收到服务端(机械臂运动控制器)的反馈数据: ")
#                     print(response)
#                 return True, response
                
#     except socket.timeout:
#         if is_debug:
#             print("[WARN]接收超时")
#     except Exception as e:
#         if is_debug:
#             print(f"[ERROR]接收异常: {e}")
    
#     return False, None


# def recv_frame_precise_v3(client_socket, is_debug=False):
#     '''终极优化版本：非阻塞模式精确接收 v3'''
#     # 临时切换到非阻塞模式
#     client_socket.setblocking(False)
    
#     try:
#         buffer = b''
#         frame_end = b'/b/f'
#         end_len = len(frame_end)
        
#         while True:
#             try:
#                 # 尝试接收数据
#                 chunk = client_socket.recv(1024)
#                 if not chunk:
#                     break
                    
#                 buffer += chunk
                
#                 # 检查是否接收到完整帧尾
#                 if len(buffer) >= end_len and buffer.endswith(frame_end):
#                     response = buffer.decode()
#                     if is_debug:
#                         print("接收到服务端(机械臂运动控制器)的反馈数据: ")
#                         print(response)
#                     return True, response
                    
#             except BlockingIOError:
#                 # 没有数据可读，继续循环
#                 continue
                
#     except Exception as e:
#         if is_debug:
#             print(f"[ERROR]接收异常: {e}")
#     finally:
#         # 恢复阻塞模式
#         client_socket.setblocking(True)
    
#     return False, None

# def recv_frame_precise_v4(client_socket, is_debug=False):
#     '''最优化版本：动态缓冲区大小 v4'''
#     try:
#         buffer = b''
#         frame_end = b'/b/f'
#         end_len = len(frame_end)
#         expected_size = 100  # 根据你的数据大小预估
        
#         while True:
#             # 动态调整接收大小
#             remaining = max(1, expected_size - len(buffer))
#             chunk_size = min(remaining, 64)
            
#             chunk = client_socket.recv(chunk_size)
#             if not chunk:
#                 break
                
#             buffer += chunk
            
#             # 检查是否接收到完整帧尾
#             if len(buffer) >= end_len and buffer.endswith(frame_end):
#                 response = buffer.decode()
#                 if is_debug:
#                     print("接收到服务端(机械臂运动控制器)的反馈数据: ")
#                     print(response)
#                 return True, response
            
#             # 如果缓冲区太大，可能有问题
#             if len(buffer) > 500:
#                 if is_debug:
#                     print("[WARN]接收数据过大，可能有问题")
#                 break
                
#     except socket.timeout:
#         if is_debug:
#             print("[WARN]接收超时")
#     except Exception as e:
#         if is_debug:
#             print(f"[ERROR]接收异常: {e}")
    
#     return False, None


def recv_frame_precise(client_socket, is_debug=False):
    return recv_frame_precise_v1(client_socket, is_debug=is_debug)

def test_send_recv_with_timing(is_debug=False):
    '''测试数据收发并统计详细时间'''
    # 命令字符串
    cmd_str = "/f/bIII52III377III18IIIGetActualTCPPose()III/b/f"
    
    if is_debug:
        print(f"给客户端发送请求数据: \n{cmd_str}")
    
    # 记录发送开始时间
    send_start = time.perf_counter()
    
    # 发送数据
    client_socket.sendall(cmd_str.encode())
    
    # 记录发送结束时间
    send_end = time.perf_counter()
    
    # 记录接收开始时间
    recv_start = time.perf_counter()
    
    # 接收数据
    ret, response_str = recv_frame_precise(client_socket, is_debug=is_debug)
    
    # 记录接收结束时间
    recv_end = time.perf_counter()
    
    # 计算各阶段耗时
    send_time = (send_end - send_start) * 1000  # 转换为毫秒
    recv_time = (recv_end - recv_start) * 1000  # 转换为毫秒
    total_time = (recv_end - send_start) * 1000  # 总时间
    
    return ret, send_time, recv_time, total_time

# 单次测试
print("\n=== 单次通信测试 ===")
ret, send_ms, recv_ms, total_ms = test_send_recv_with_timing(is_debug=True)
print(f"发送耗时: {send_ms:.6f} ms")
print(f"接收耗时: {recv_ms:.6f} ms")
print(f"总耗时: {total_ms:.6f} ms")

def test_socket_speed_detailed(test_func, n_repeat=1000):
    '''测试Socket通信速度并统计详细时间信息'''
    print(f"\n=== 开始 {n_repeat} 次通信性能测试 ===")
    
    # 记录开始时间
    start_time = time.perf_counter()
    
    # 统计变量
    success_cnt = 0
    total_send_time = 0.0
    total_recv_time = 0.0
    total_comm_time = 0.0
    
    min_send_time = float('inf')
    max_send_time = 0.0
    min_recv_time = float('inf')
    max_recv_time = 0.0
    min_total_time = float('inf')
    max_total_time = 0.0
    
    for i in range(n_repeat):
        ret, send_ms, recv_ms, total_ms = test_func(is_debug=False)
        
        if ret:
            success_cnt += 1
            total_send_time += send_ms
            total_recv_time += recv_ms
            total_comm_time += total_ms
            
            # 更新最小最大值
            min_send_time = min(min_send_time, send_ms)
            max_send_time = max(max_send_time, send_ms)
            min_recv_time = min(min_recv_time, recv_ms)
            max_recv_time = max(max_recv_time, recv_ms)
            min_total_time = min(min_total_time, total_ms)
            max_total_time = max(max_total_time, total_ms)
    
    end_time = time.perf_counter()
    elapsed_time = end_time - start_time
    
    # 计算平均值
    if success_cnt > 0:
        avg_send_time = total_send_time / success_cnt
        avg_recv_time = total_recv_time / success_cnt
        avg_total_time = total_comm_time / success_cnt
    else:
        avg_send_time = avg_recv_time = avg_total_time = 0.0
        min_send_time = min_recv_time = min_total_time = 0.0
    
    # 输出详细统计结果
    print(f"\n=== 性能测试结果 ===")
    print(f"测试次数: {n_repeat}")
    print(f"成功次数: {success_cnt}")
    print(f"失败次数: {n_repeat - success_cnt}")
    print(f"成功率: {success_cnt/n_repeat*100.0:.2f}%")
    print(f"总测试耗时: {elapsed_time:.3f} 秒")
    
    print(f"\n=== 发送时间统计 ===")
    print(f"平均发送时间: {avg_send_time:.6f} ms")
    print(f"最小发送时间: {min_send_time:.6f} ms")
    print(f"最大发送时间: {max_send_time:.6f} ms")
    
    print(f"\n=== 接收时间统计 ===")
    print(f"平均接收时间: {avg_recv_time:.6f} ms")
    print(f"最小接收时间: {min_recv_time:.6f} ms")
    print(f"最大接收时间: {max_recv_time:.6f} ms")
    
    print(f"\n=== 总通信时间统计 ===")
    print(f"平均总时间: {avg_total_time:.6f} ms")
    print(f"最小总时间: {min_total_time:.6f} ms")
    print(f"最大总时间: {max_total_time:.6f} ms")
    
    print(f"\n=== 时间占比分析 ===")
    if avg_total_time > 0:
        send_ratio = (avg_send_time / avg_total_time) * 100
        recv_ratio = (avg_recv_time / avg_total_time) * 100
        print(f"发送时间占比: {send_ratio:.2f}%")
        print(f"接收时间占比: {recv_ratio:.2f}%")
    
    return avg_total_time

# 执行性能测试
test_socket_speed_detailed(test_send_recv_with_timing, 1000)

# 关闭连接
# client_socket.close()