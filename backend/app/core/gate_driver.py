"""
Barrier gate drivers.

The pipeline never talks to hardware directly; it calls `gate_driver.open(...)` and
`gate_driver.close()`. Pick the driver with GATE_DRIVER in backend/.env:

  simulated   (default) No hardware. The barrier only moves on the dashboard.
  http_relay  Sends an HTTP request to a network relay board (ESP32/ESP8266 with
              Tasmota or ESPHome, Shelly 1, Sonoff, etc.) whose relay contact is wired
              to the barrier controller's "open" push-button input.

To support other hardware (USB relay, Raspberry Pi GPIO, Modbus PLC...), subclass
GateDriver, implement open() and close(), and register it in `build_gate_driver`.
"""
import logging
import urllib.request
from abc import ABC, abstractmethod
from typing import Optional

from app import config

logger = logging.getLogger(__name__)


class GateDriverError(RuntimeError):
    pass


class GateDriver(ABC):
    name = "base"

    @abstractmethod
    def open(self, duration_sec: float, reason: str = "") -> None:
        """Opens the barrier. Raise GateDriverError if the command could not be delivered."""

    @abstractmethod
    def close(self, reason: str = "") -> None:
        """Closes the barrier (or does nothing for auto-closing barriers)."""

    def describe(self) -> dict:
        return {"driver": self.name}


class SimulatedGateDriver(GateDriver):
    """No hardware: logs commands so the rest of the system behaves as if a gate existed."""
    name = "simulated"

    def __init__(self):
        self.last_command: Optional[str] = None

    def open(self, duration_sec: float, reason: str = "") -> None:
        self.last_command = "OPEN"
        logger.info(f"[SimulatedGate] OPEN for {duration_sec:.0f}s ({reason or 'no reason given'})")

    def close(self, reason: str = "") -> None:
        self.last_command = "CLOSE"
        logger.info(f"[SimulatedGate] CLOSE ({reason or 'no reason given'})")


class HttpRelayGateDriver(GateDriver):
    """
    Pulses a network relay over HTTP.

    Most boom barriers have a dry-contact "OPEN" input meant for a push button or a
    loop detector. A relay that briefly closes that contact opens the barrier, and the
    barrier's own controller closes it again after the car passes. In that setup only
    GATE_RELAY_OPEN_URL is needed (e.g. Tasmota pulse: http://<ip>/cm?cmnd=Backlog%20Power1%20ON%3BDelay%2010%3BPower1%20OFF).
    If the barrier needs an explicit close command, set GATE_RELAY_CLOSE_URL as well.
    """
    name = "http_relay"

    def __init__(self, open_url: str, close_url: str = "", method: str = "GET", timeout: float = 3.0):
        if not open_url:
            raise ValueError("GATE_RELAY_OPEN_URL must be set when GATE_DRIVER=http_relay")
        self.open_url = open_url
        self.close_url = close_url
        self.method = method if method in ("GET", "POST") else "GET"
        self.timeout = timeout

    def _send(self, url: str, action: str) -> None:
        req = urllib.request.Request(url, method=self.method, data=b"" if self.method == "POST" else None)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                if resp.status >= 400:
                    raise GateDriverError(f"relay returned HTTP {resp.status}")
        except GateDriverError:
            raise
        except Exception as e:
            raise GateDriverError(f"{action} command to relay failed: {e}") from e

    def open(self, duration_sec: float, reason: str = "") -> None:
        self._send(self.open_url, "OPEN")
        logger.info(f"[HttpRelayGate] OPEN sent ({reason})")

    def close(self, reason: str = "") -> None:
        if self.close_url:
            self._send(self.close_url, "CLOSE")
            logger.info(f"[HttpRelayGate] CLOSE sent ({reason})")

    def describe(self) -> dict:
        return {"driver": self.name, "has_close_url": bool(self.close_url)}


def build_gate_driver(kind: Optional[str] = None) -> GateDriver:
    kind = (kind or config.GATE_DRIVER or "simulated").lower()
    if kind == "http_relay":
        return HttpRelayGateDriver(
            open_url=config.GATE_RELAY_OPEN_URL,
            close_url=config.GATE_RELAY_CLOSE_URL,
            method=config.GATE_RELAY_METHOD,
            timeout=config.GATE_RELAY_TIMEOUT_SECONDS,
        )
    if kind != "simulated":
        logger.warning(f"Unknown GATE_DRIVER '{kind}', using simulated gate.")
    return SimulatedGateDriver()
