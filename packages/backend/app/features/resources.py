import os

import psutil

from app.schemas import Resources


class ResourceMonitor:
    def current(self) -> Resources:
        process = psutil.Process(os.getpid())
        cpu = psutil.cpu_percent(interval=None)
        ram_mb = process.memory_info().rss / 1024 / 1024
        return Resources(cpu=round(cpu, 1), ramMb=round(ram_mb, 1))
