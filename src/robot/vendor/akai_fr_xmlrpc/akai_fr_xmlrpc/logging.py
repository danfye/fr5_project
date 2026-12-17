"""
日志系统

提供可配置的日志记录功能
"""

import os
import logging
import threading
from datetime import datetime
from queue import Queue
from logging.handlers import RotatingFileHandler
from typing import Optional


class BufferedFileHandler(RotatingFileHandler):
    """带缓冲的文件日志处理器"""

    def __init__(self, filename, mode='a', maxBytes=0, backupCount=0, encoding=None, delay=False):
        super().__init__(filename, mode, maxBytes, backupCount, encoding, delay)
        self.buffer = []
        self._log_queue: Optional[Queue] = None
        self._log_output_model: int = -1

    def emit(self, record):
        if self._log_output_model == 2 and self._log_queue is not None:
            self._log_queue.put(record)
        else:
            self.buffer.append(record)
            if len(self.buffer) >= 50:
                for r in self.buffer:
                    super().emit(r)
                self.buffer = []

    def set_log_config(self, queue: Queue, output_model: int):
        """设置日志配置"""
        self._log_queue = queue
        self._log_output_model = output_model


class LogWriterThread(threading.Thread):
    """日志写入线程"""

    def __init__(self, queue: Queue, log_handler):
        super().__init__()
        self.queue = queue
        self.log_handler = log_handler
        self.daemon = True

    def run(self):
        while True:
            record = self.queue.get()
            if record is None:
                break
            try:
                log_entry = self.log_handler.format(record)
                self.log_handler.stream.write(log_entry + self.log_handler.terminator)
                self.log_handler.flush()
            except Exception:
                pass


class Logger:
    """日志管理器"""

    def __init__(self, name: str = "AkaiFrXmlRPC"):
        self.logger: Optional[logging.Logger] = None
        self.name = name
        self.output_model: int = -1
        self._log_queue: Queue = Queue(maxsize=10000 * 1024)
        self._logging_thread: Optional[LogWriterThread] = None
        self._log_handler: Optional[BufferedFileHandler] = None

    def setup(
        self,
        output_model: int = 1,
        file_path: str = "",
        file_num: int = 5,
        log_level: int = logging.DEBUG
    ) -> int:
        """
        设置日志系统

        Args:
            output_model: 输出模式 0-文件, 1-缓冲文件, 2-缓冲异步文件
            file_path: 日志文件路径
            file_num: 保留日志文件数量
            log_level: 日志级别

        Returns:
            0 成功, -1 失败
        """
        self.logger = logging.getLogger(f"{self.name}_{id(self)}")
        self.output_model = output_model

        if not file_path:
            current_datetime = datetime.now()
            formatted_date = current_datetime.strftime("%Y%m%d")
            file_name = f"fairino_{formatted_date}.log"
            file_path = os.path.join(os.getcwd(), file_name)
        else:
            file_path = os.path.abspath(file_path)

        directory = os.path.dirname(file_path)
        if directory and not os.path.exists(directory):
            return -1

        self._log_handler = None

        if output_model == 0:
            self._log_handler = RotatingFileHandler(
                file_path, maxBytes=50 * 1024, backupCount=file_num
            )
        elif output_model == 1:
            self._log_handler = BufferedFileHandler(
                file_path, mode='a', maxBytes=50 * 1024, backupCount=file_num
            )
            self._log_handler.set_log_config(self._log_queue, output_model)
        elif output_model == 2:
            self._log_handler = BufferedFileHandler(
                file_path, mode='a', maxBytes=50 * 1024, backupCount=file_num
            )
            self._log_handler.set_log_config(self._log_queue, output_model)
            self._start_logging_thread()

        if self._log_handler:
            formatter = logging.Formatter(
                '[%(levelname)s] [%(asctime)s pid:%(process)d]  %(message)s'
            )
            self._log_handler.setFormatter(formatter)
            self.logger.addHandler(self._log_handler)
            self.logger.setLevel(log_level)
            return 0

        return -1

    def _start_logging_thread(self):
        """启动日志写入线程"""
        if self._log_handler and not self._logging_thread:
            self._logging_thread = LogWriterThread(self._log_queue, self._log_handler)
            self._logging_thread.start()

    def stop(self):
        """停止日志系统"""
        if self._logging_thread and self._logging_thread.is_alive():
            self._log_queue.put(None)
            self._logging_thread.join(timeout=2.0)

    def set_level(self, lvl: int):
        """设置日志级别"""
        if self.logger:
            levels = {1: logging.ERROR, 2: logging.WARNING, 3: logging.INFO, 4: logging.DEBUG}
            self.logger.setLevel(levels.get(lvl, logging.DEBUG))

    def debug(self, message: str):
        if self.logger:
            self.logger.debug(message)

    def info(self, message: str):
        if self.logger:
            self.logger.info(message)

    def warning(self, message: str):
        if self.logger:
            self.logger.warning(message)

    def error(self, message: str):
        if self.logger:
            self.logger.error(message)


def log_call(func):
    """记录函数调用的装饰器"""
    from functools import wraps

    @wraps(func)
    def wrapper(self, *args, **kwargs):
        args_str = ', '.join(map(repr, args))
        kwargs_str = ', '.join([f"{key}={value}" for key, value in kwargs.items()])
        if kwargs_str == "":
            call_message = f"Calling {func.__name__}({args_str})."
        else:
            call_message = f"Calling {func.__name__}({args_str},{kwargs_str})."

        if hasattr(self, 'log_info'):
            self.log_info(call_message)

        result = func(self, *args, **kwargs)

        if hasattr(self, 'log_debug'):
            if isinstance(result, (list, tuple)) and len(result) > 0:
                if result[0] == 0:
                    self.log_debug(f"{func.__name__} returned: {result}.")
                else:
                    self.log_error(f"{func.__name__} Error occurred. returned: {result}")
            else:
                if result == 0:
                    self.log_debug(f"{func.__name__} returned: {result}.")
                else:
                    self.log_error(f"{func.__name__} Error occurred. returned: {result}")

        return result

    return wrapper
