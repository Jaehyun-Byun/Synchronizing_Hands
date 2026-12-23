"""Non-blocking UDP bridge for expert Pico input and helper Pico GC9A01 output."""

from __future__ import annotations

import select
import socket
import statistics
from typing import List, Optional, Tuple

from ..config import NetworkConfig
from .packets import (
    RESULT_MAGIC,
    RESULT_STRUCT,
    SensorPacket,
    now_ms,
    pack_result_packet,
    parse_sensor_packet,
    start_finder,
)


class UdpBridge:
    """Manages UDP 6100 (sensor input), UDP 6101 (result output + RTT), and UDP 6002 (finder)."""

    def __init__(self, cfg: NetworkConfig | None = None, enable_result_port: bool = True) -> None:
        self.cfg = cfg or NetworkConfig()
        start_finder(self.cfg)

        # SO_REUSEADDR 를 쓰지 않는다: Windows 에서는 다른 허브가 쓰는 포트를 빼앗아 패킷이 둘로 갈린다
        self._sens = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sens.bind(("0.0.0.0", self.cfg.sensor_port))

        self._res: Optional[socket.socket] = None
        if enable_result_port:
            self._res = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self._res.bind(("0.0.0.0", self.cfg.result_port))

        self.sender_addr: Optional[Tuple[str, int]] = None
        self.receiver_addr: Optional[Tuple[str, int]] = None
        self._rtts_ms: List[int] = []

    def poll_packet(self, timeout_s: float = 0.1) -> Optional[SensorPacket]:
        watch = [self._sens] + ([self._res] if self._res is not None else [])
        ready, _, _ = select.select(watch, [], [], timeout_s)

        if self._res is not None and self._res in ready:
            try:
                data, addr = self._res.recvfrom(64)
                if data == b"HELLO":
                    self.receiver_addr = addr
                elif len(data) == RESULT_STRUCT.size and data[:2] == RESULT_MAGIC:
                    t_sent = RESULT_STRUCT.unpack(data)[5]
                    self._rtts_ms.append((now_ms() - t_sent) & 0xFFFFFFFF)
            except OSError:
                pass

        if self._sens in ready:
            try:
                data, addr = self._sens.recvfrom(2048)
                pkt = parse_sensor_packet(data)
                self.sender_addr = addr
                return pkt
            except (OSError, ValueError):
                return None
        return None

    def send_result(self, state: int, prob_pct: int, ring: int = 0, flags: int = 0) -> bool:
        if self._res is None or self.receiver_addr is None:
            return False
        pkt = pack_result_packet(state=state, prob_pct=prob_pct, ring=ring, flags=flags)
        try:
            self._res.sendto(pkt, self.receiver_addr)
            return True
        except OSError:
            return False

    def pop_median_rtt_ms(self) -> Optional[float]:
        if not self._rtts_ms:
            return None
        med = float(statistics.median(self._rtts_ms))
        self._rtts_ms.clear()
        return med

    def close(self) -> None:
        self._sens.close()
        if self._res is not None:
            self._res.close()
