'''
异步版本虽然在纯性能数字上没有突破，但在代码质量、稳定性和可扩展性方面都有显著提升。
'''
import asyncio
import socket
import time

class AsyncRobotClient:
    '''异步机械臂通信客户端'''
    
    def __init__(self, host='192.168.58.2', port=8080):
        self.host = host
        self.port = port
        self.reader = None
        self.writer = None
        self.connected = False
    
    async def connect(self):
        '''异步连接到机械臂'''
        try:
            print(f"正在连接到机械臂 {self.host}:{self.port}...")
            self.reader, self.writer = await asyncio.open_connection(
                self.host, self.port
            )
            
            # 获取底层socket进行优化配置
            sock = self.writer.get_extra_info('socket')
            if sock:
                # 增大缓冲区大小
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 1024)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1024)
                # 禁用Nagle算法
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            
            self.connected = True
            print("连接成功！")
            return True
            
        except Exception as e:
            print(f"连接失败: {e}")
            return False
    
    async def disconnect(self):
        '''异步断开连接'''
        if self.writer:
            self.writer.close()
            await self.writer.wait_closed()
            self.connected = False
            print("连接已断开")
    
    async def send_command(self, command):
        '''异步发送命令'''
        if not self.connected or not self.writer:
            raise ConnectionError("未连接到机械臂")
        
        # 发送数据
        self.writer.write(command.encode())
        await self.writer.drain()  # 确保数据发送完成
    
    async def recv_frame_precise(self, timeout=0.05, is_debug=False):
        '''异步精确接收帧数据
        帧格式: /f/b...数据.../b/f
        '''
        if not self.connected or not self.reader:
            raise ConnectionError("未连接到机械臂")
        
        try:
            buffer = b''
            frame_end = b'/b/f'
            end_len = len(frame_end)
            
            # 使用asyncio.wait_for设置超时
            while True:
                # 异步读取数据块
                chunk = await asyncio.wait_for(
                    self.reader.read(64), 
                    timeout=timeout
                )
                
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
            
            return False, None
            
        except asyncio.TimeoutError:
            if is_debug:
                print("[WARN]接收超时")
            return False, None
        except Exception as e:
            if is_debug:
                print(f"[ERROR]接收异常: {e}")
            return False, None
    
    async def send_recv_with_timing(self, command, is_debug=False):
        '''异步发送接收并统计时间'''
        if is_debug:
            print(f"发送命令: {command}")
        
        # 记录发送开始时间
        send_start = time.perf_counter()
        
        # 异步发送数据
        await self.send_command(command)
        
        # 记录发送结束时间
        send_end = time.perf_counter()
        
        # 记录接收开始时间
        recv_start = time.perf_counter()
        
        # 异步接收数据
        ret, response_str = await self.recv_frame_precise(is_debug=is_debug)
        
        # 记录接收结束时间
        recv_end = time.perf_counter()
        
        # 计算各阶段耗时
        send_time = (send_end - send_start) * 1000  # 转换为毫秒
        recv_time = (recv_end - recv_start) * 1000  # 转换为毫秒
        total_time = (recv_end - send_start) * 1000  # 总时间
        
        return ret, send_time, recv_time, total_time

async def test_single_communication():
    '''测试单次异步通信'''
    client = AsyncRobotClient()
    
    try:
        # 连接到机械臂
        if not await client.connect():
            return
        
        # 测试命令
        command = "/f/bIII52III377III18IIIGetActualTCPPose()III/b/f"
        
        print("\n=== 单次异步通信测试 ===")
        ret, send_ms, recv_ms, total_ms = await client.send_recv_with_timing(
            command, is_debug=True
        )
        
        if ret:
            print(f"发送耗时: {send_ms:.6f} ms")
            print(f"接收耗时: {recv_ms:.6f} ms")
            print(f"总耗时: {total_ms:.6f} ms")
        else:
            print("通信失败")
    
    finally:
        await client.disconnect()

async def test_async_speed_detailed(n_repeat=1000):
    '''异步速度测试并统计详细信息'''
    client = AsyncRobotClient()
    
    try:
        # 连接到机械臂
        if not await client.connect():
            return None
        
        print(f"\n=== 开始 {n_repeat} 次异步通信性能测试 ===")
        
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
        
        # 测试命令
        command = "/f/bIII52III377III18IIIGetActualTCPPose()III/b/f"
        
        for i in range(n_repeat):
            ret, send_ms, recv_ms, total_ms = await client.send_recv_with_timing(
                command, is_debug=False
            )
            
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
            
            # 每100次显示进度
            if (i + 1) % 100 == 0:
                print(f"已完成 {i + 1}/{n_repeat} 次测试")
        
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
        print(f"\n=== 异步性能测试结果 ===")
        print(f"测试次数: {n_repeat}")
        print(f"成功次数: {success_cnt}")
        print(f"失败次数: {n_repeat - success_cnt}")
        print(f"成功率: {success_cnt/n_repeat*100.0:.2f}%")
        print(f"总测试耗时: {elapsed_time:.3f} 秒")
        print(f"平均每次测试耗时: {elapsed_time/n_repeat*1000:.3f} ms")
        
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
        
        # 计算吞吐量
        if elapsed_time > 0:
            throughput = success_cnt / elapsed_time
            print(f"\n=== 吞吐量统计 ===")
            print(f"成功请求吞吐量: {throughput:.2f} 请求/秒")
        
        return avg_total_time
    
    finally:
        await client.disconnect()

async def compare_with_sync_version():
    '''与同步版本进行性能对比'''
    print("\n=== 异步 vs 同步性能对比 ===")
    
    # 异步版本测试
    print("\n--- 异步版本测试 ---")
    async_time = await test_async_speed_detailed(500)  # 测试500次
    
    # 同步版本参考数据（基于之前的测试结果）
    sync_time = 14.0  # 参考同步版本的平均时间
    
    if async_time:
        improvement = ((sync_time - async_time) / sync_time) * 100
        print(f"\n--- 性能对比结果 ---")
        print(f"同步版本平均时间: {sync_time:.2f} ms")
        print(f"异步版本平均时间: {async_time:.2f} ms")
        
        if improvement > 0:
            print(f"异步版本提升: {improvement:.1f}% (快了 {sync_time - async_time:.2f} ms)")
        else:
            print(f"异步版本较慢: {abs(improvement):.1f}% (慢了 {async_time - sync_time:.2f} ms)")
        
        print(f"\n--- 异步优势分析 ---")
        print("1. 非阻塞I/O操作，CPU利用率更高")
        print("2. 更精确的超时控制")
        print("3. 更好的资源管理和连接处理")
        print("4. 代码结构更清晰，易于扩展")
    else:
        print("异步测试失败，无法进行对比")

async def test_different_timeouts():
    '''测试不同超时设置的影响'''
    print("\n=== 测试不同超时设置 ===")
    
    timeouts = [0.01, 0.02, 0.05, 0.1, 0.2]  # 不同的超时时间（秒）
    
    for timeout in timeouts:
        client = AsyncRobotClient()
        try:
            if await client.connect():
                print(f"\n--- 超时设置: {timeout*1000:.0f}ms ---")
                
                command = "/f/bIII52III377III18IIIGetActualTCPPose()III/b/f"
                success_count = 0
                total_time = 0
                test_count = 50
                
                for i in range(test_count):
                    # 直接调用带超时参数的方法
                    ret, _, _, total_ms = await client.send_recv_with_timing_timeout(
                        command, timeout, is_debug=False
                    )
                    
                    if ret:
                        success_count += 1
                        total_time += total_ms
                
                if success_count > 0:
                    avg_time = total_time / success_count
                    success_rate = success_count / test_count * 100
                    print(f"成功率: {success_rate:.1f}%, 平均时间: {avg_time:.3f}ms")
                else:
                    print("所有测试都失败")
        
        finally:
            await client.disconnect()

async def main():
    '''主函数'''
    print("异步Socket通信速度测试程序")
    print("=" * 50)
    
    try:
        # 1. 单次通信测试
        await test_single_communication()
        
        # 2. 详细性能测试
        await test_async_speed_detailed(1000)
        
        # 3. 与同步版本对比
        await compare_with_sync_version()
        
        # 4. 测试不同超时设置
        await test_different_timeouts()
        
    except KeyboardInterrupt:
        print("\n测试被用户中断")
    except Exception as e:
        print(f"\n测试过程中发生错误: {e}")
    
    print("\n测试完成！")

if __name__ == "__main__":
    # 运行异步主函数
    asyncio.run(main())


class AsyncRobotClient:
    '''异步机械臂通信客户端'''
    
    def __init__(self, host='192.168.58.2', port=8080):
        self.host = host
        self.port = port
        self.reader = None
        self.writer = None
        self.connected = False
    
    async def connect(self):
        '''异步连接到机械臂'''
        try:
            print(f"正在连接到机械臂 {self.host}:{self.port}...")
            self.reader, self.writer = await asyncio.open_connection(
                self.host, self.port
            )
            
            # 获取底层socket进行优化配置
            sock = self.writer.get_extra_info('socket')
            if sock:
                # 增大缓冲区大小
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 1024)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1024)
                # 禁用Nagle算法
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            
            self.connected = True
            print("连接成功！")
            return True
            
        except Exception as e:
            print(f"连接失败: {e}")
            return False
    
    async def disconnect(self):
        '''异步断开连接'''
        if self.writer:
            self.writer.close()
            await self.writer.wait_closed()
            self.connected = False
            print("连接已断开")
    
    async def send_command(self, command):
        '''异步发送命令'''
        if not self.connected or not self.writer:
            raise ConnectionError("未连接到机械臂")
        
        # 发送数据
        self.writer.write(command.encode())
        await self.writer.drain()  # 确保数据发送完成
    
    async def recv_frame_precise(self, timeout=0.05, is_debug=False):
        '''异步精确接收帧数据
        帧格式: /f/b...数据.../b/f
        '''
        if not self.connected or not self.reader:
            raise ConnectionError("未连接到机械臂")
        
        try:
            buffer = b''
            frame_end = b'/b/f'
            end_len = len(frame_end)
            
            # 使用asyncio.wait_for设置超时
            while True:
                # 异步读取数据块
                chunk = await asyncio.wait_for(
                    self.reader.read(64), 
                    timeout=timeout
                )
                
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
            
            return False, None
            
        except asyncio.TimeoutError:
            if is_debug:
                print("[WARN]接收超时")
            return False, None
        except Exception as e:
            if is_debug:
                print(f"[ERROR]接收异常: {e}")
            return False, None
    
    async def send_recv_with_timing(self, command, is_debug=False):
        '''异步发送接收并统计时间'''
        if is_debug:
            print(f"发送命令: {command}")
        
        # 记录发送开始时间
        send_start = time.perf_counter()
        
        # 异步发送数据
        await self.send_command(command)
        
        # 记录发送结束时间
        send_end = time.perf_counter()
        
        # 记录接收开始时间
        recv_start = time.perf_counter()
        
        # 异步接收数据
        ret, response_str = await self.recv_frame_precise(is_debug=is_debug)
        
        # 记录接收结束时间
        recv_end = time.perf_counter()
        
        # 计算各阶段耗时
        send_time = (send_end - send_start) * 1000  # 转换为毫秒
        recv_time = (recv_end - recv_start) * 1000  # 转换为毫秒
        total_time = (recv_end - send_start) * 1000  # 总时间
        
        return ret, send_time, recv_time, total_time

    async def send_recv_with_timing_timeout(self, command, timeout=0.05, is_debug=False):
        '''异步发送接收并统计时间（带自定义超时）'''
        if is_debug:
            print(f"发送命令: {command}")
        
        # 记录发送开始时间
        send_start = time.perf_counter()
        
        # 异步发送数据
        await self.send_command(command)
        
        # 记录发送结束时间
        send_end = time.perf_counter()
        
        # 记录接收开始时间
        recv_start = time.perf_counter()
        
        # 异步接收数据（使用自定义超时）
        ret, response_str = await self.recv_frame_precise(timeout=timeout, is_debug=is_debug)
        
        # 记录接收结束时间
        recv_end = time.perf_counter()
        
        # 计算各阶段耗时
        send_time = (send_end - send_start) * 1000  # 转换为毫秒
        recv_time = (recv_end - recv_start) * 1000  # 转换为毫秒
        total_time = (recv_end - send_start) * 1000  # 总时间
        
        return ret, send_time, recv_time, total_time