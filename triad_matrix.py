"""Async TCP client and multi-channel abstraction for the Triad AMS 16x16 Audio Matrix."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
import logging
import socket
from typing import Any

from .const import TCP_TIMEOUT
from .matrix_commands import (
    setHighShelf_Freq,
    setHighShelf_Gain,
    setHighShelf_Q,
    setLowShelf_Freq,
    setLowShelf_Gain,
    setLowShelf_Q,
    setOutputBass,
    setOutputLoudnessOff,
    setOutputLoudnessOn,
    setOutputToInput,
    setOutputTreble,
    setOutputVolume,
)

_LOGGER = logging.getLogger(__name__)


def normalize_channels(channels: int | Sequence[int]) -> tuple[int, ...]:
    """Normalize a single channel or sequence of channels into a validated tuple (1..16)."""
    if isinstance(channels, int):
        raw_list = [channels]
    else:
        raw_list = [int(ch) for ch in channels]

    seen: set[int] = set()
    result: list[int] = []
    for ch in raw_list:
        if not 1 <= ch <= 16:
            raise ValueError(f"Triad matrix channel out of range (1..16): {ch}")
        if ch not in seen:
            seen.add(ch)
            result.append(ch)

    if not result:
        raise ValueError("At least one Triad matrix channel is required")
    return tuple(result)


def parse_zone_channels(zone: dict[str, Any]) -> tuple[int, ...]:
    """Extract normalized output channels from a config entry zone dict.

    Supports both modern ``{"channels": [4, 1]}`` and legacy ``{"channel": 4}``.
    """
    if "channels" in zone and zone["channels"]:
        return normalize_channels(zone["channels"])
    if "channel" in zone:
        return normalize_channels(int(zone["channel"]))
    raise ValueError(f"Zone config missing channel(s): {zone}")


def send_tcp_command(command, host, port, timeout: float = TCP_TIMEOUT) -> str:
    """Synchronous TCP command helper (retained for backwards compatibility)."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(timeout)
    received = ""
    try:
        sock.connect((host, port))
        _LOGGER.debug("Sending %s", command.hex())
        sock.sendall(command)
        data = sock.recv(1024)
        received = data.replace(b"\x00", b"").decode("utf-8", errors="ignore")
        _LOGGER.debug("Received: %s", received)
    except TimeoutError:
        received = "Timeout occurred during data reception"
        _LOGGER.warning("Triad matrix TCP timeout (%s:%s): %s", host, port, command.hex())
    except OSError as err:
        received = str(err)
        _LOGGER.warning("Triad matrix TCP error (%s:%s): %s", host, port, err)
    finally:
        sock.close()
    return received


class TriadMatrixClient:
    """Serialized asyncio TCP client for a Triad Audio Matrix host."""

    def __init__(self, host: str, port: int, timeout: float = TCP_TIMEOUT) -> None:
        self._host = host
        self._port = port
        self._timeout = timeout
        self._lock = asyncio.Lock()

    @property
    def host(self) -> str:
        return self._host

    @property
    def port(self) -> int:
        return self._port

    async def _send_single_unlocked(self, command: bytes | bytearray) -> str:
        """Send one TCP command while ``self._lock`` is already held."""
        writer = None
        received = ""
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(self._host, self._port),
                timeout=self._timeout,
            )
            _LOGGER.debug("Sending %s", command.hex())
            writer.write(command)
            await asyncio.wait_for(writer.drain(), timeout=self._timeout)
            data = await asyncio.wait_for(reader.read(1024), timeout=self._timeout)
            received = data.replace(b"\x00", b"").decode("utf-8", errors="ignore")
            _LOGGER.debug("Received: %s", received)
        except TimeoutError:
            received = "Timeout occurred during data reception"
            _LOGGER.warning(
                "Triad matrix TCP timeout (%s:%s) sending %s",
                self._host,
                self._port,
                command.hex(),
            )
        except OSError as err:
            received = str(err)
            _LOGGER.warning(
                "Triad matrix TCP error (%s:%s): %s",
                self._host,
                self._port,
                err,
            )
        finally:
            if writer is not None:
                writer.close()
                try:
                    await asyncio.wait_for(writer.wait_closed(), timeout=1.0)
                except (TimeoutError, OSError):
                    pass
        return received

    async def async_send_command(self, command: bytes | bytearray) -> str:
        """Send a single command to the Triad matrix without blocking the event loop."""
        async with self._lock:
            return await self._send_single_unlocked(command)

    async def async_send_commands(
        self, commands: Sequence[bytes | bytearray]
    ) -> list[str]:
        """Send multiple commands back-to-back under a single lock acquisition."""
        async with self._lock:
            return [await self._send_single_unlocked(cmd) for cmd in commands]


class TriadMatrixOutputChannel:
    """Represents one or more linked physical output channels on a Triad Audio Matrix."""

    def __init__(
        self,
        host: str,
        port: int,
        channel: int | Sequence[int],
        client: TriadMatrixClient | None = None,
    ) -> None:
        self._host = host
        self._port = port
        self._channels: tuple[int, ...] = normalize_channels(channel)
        self._client = client or TriadMatrixClient(host, port)
        self._source: int = 0
        self._volume: float = 0.0
        self._loudness: bool = False
        self._bass: int = 0
        self._treble: int = 0
        self._low_shelf_freq: int = 100
        self._low_shelf_gain: int = 0
        self._low_shelf_q: int = 1
        self._high_shelf_freq: int = 10000
        self._high_shelf_gain: int = 0
        self._high_shelf_q: int = 1

    @property
    def host(self) -> str:
        return self._host

    @property
    def port(self) -> int:
        return self._port

    @property
    def channel(self) -> int:
        """Primary output channel number (used as stable zone identifier)."""
        return self._channels[0]

    @property
    def channels(self) -> tuple[int, ...]:
        """All physical matrix output channels controlled by this zone."""
        return self._channels

    def _build_source_commands(self, value: int) -> list[bytearray]:
        source_val = max(0, min(16, int(value)))
        self._source = source_val
        input_byte = 16 if source_val == 0 else source_val - 1
        commands: list[bytearray] = []
        for ch in self._channels:
            data = setOutputToInput[:]
            data.append(ch - 1)
            data.append(input_byte)
            commands.append(data)
        return commands

    def _build_volume_commands(self, value: float) -> list[bytearray]:
        clamped = max(0.0, min(1.0, float(value)))
        self._volume = clamped
        vol_byte = max(0, min(160, int(round(clamped * 160))))
        commands: list[bytearray] = []
        for ch in self._channels:
            data = setOutputVolume[:]
            data.append(ch - 1)
            data.append(vol_byte)
            commands.append(data)
        return commands

    def _build_loudness_commands(self, value: bool) -> list[bytearray]:
        self._loudness = bool(value)
        base = setOutputLoudnessOn if self._loudness else setOutputLoudnessOff
        commands: list[bytearray] = []
        for ch in self._channels:
            data = base[:]
            data.append(ch - 1)
            commands.append(data)
        return commands

    def _build_bass_commands(self, value: int) -> list[bytearray]:
        clamped = max(-12, min(12, int(value)))
        self._bass = clamped
        # Triad AMS 16 bass range is 0x00 (-12 dB) .. 0x18 (0 dB) .. 0x30 (+12 dB) in 0.5 dB steps
        val_byte = (clamped + 12) * 2
        commands: list[bytearray] = []
        for ch in self._channels:
            data = setOutputBass[:]
            data.append(ch - 1)
            data.append(val_byte)
            commands.append(data)
        return commands

    def _build_treble_commands(self, value: int) -> list[bytearray]:
        clamped = max(-12, min(12, int(value)))
        self._treble = clamped
        # Triad AMS 16 treble range is 0x00 (-12 dB) .. 0x18 (0 dB) .. 0x30 (+12 dB) in 0.5 dB steps
        val_byte = (clamped + 12) * 2
        commands: list[bytearray] = []
        for ch in self._channels:
            data = setOutputTreble[:]
            data.append(ch - 1)
            data.append(val_byte)
            commands.append(data)
        return commands

    # --- Async hardware setters (preferred inside Home Assistant) ---

    async def async_set_source(self, value: int) -> str:
        commands = self._build_source_commands(value)
        _LOGGER.debug(
            "Setting zone outputs %s to input %s", self._channels, self._source
        )
        responses = await self._client.async_send_commands(commands)
        return responses[-1] if responses else ""

    async def async_set_volume(self, value: float) -> str:
        commands = self._build_volume_commands(value)
        responses = await self._client.async_send_commands(commands)
        return responses[-1] if responses else ""

    async def async_set_loudness(self, value: bool) -> str:
        commands = self._build_loudness_commands(value)
        responses = await self._client.async_send_commands(commands)
        return responses[-1] if responses else ""

    async def async_set_bass(self, value: int) -> str:
        commands = self._build_bass_commands(value)
        responses = await self._client.async_send_commands(commands)
        return responses[-1] if responses else ""

    async def async_set_treble(self, value: int) -> str:
        commands = self._build_treble_commands(value)
        responses = await self._client.async_send_commands(commands)
        return responses[-1] if responses else ""

    async def async_set_eq_property(self, prop: str, value: int) -> str:
        """Set an EQ property asynchronously across all channels in this zone."""
        if prop == "bass":
            return await self.async_set_bass(value)
        if prop == "treble":
            return await self.async_set_treble(value)

        commands: list[bytearray] = []
        if prop == "low_shelf_freq":
            self._low_shelf_freq = max(0, int(value))
            payload = self._low_shelf_freq.to_bytes(4, byteorder="big")
            for ch in self._channels:
                data = setLowShelf_Freq[:]
                data.append(ch - 1)
                data.extend(payload)
                commands.append(data)
        elif prop == "low_shelf_gain":
            self._low_shelf_gain = max(0, min(255, int(value)))
            for ch in self._channels:
                data = setLowShelf_Gain[:]
                data.append(ch - 1)
                data.append(self._low_shelf_gain)
                commands.append(data)
        elif prop == "low_shelf_q":
            self._low_shelf_q = max(0, min(255, int(value)))
            for ch in self._channels:
                data = setLowShelf_Q[:]
                data.append(ch - 1)
                data.append(self._low_shelf_q)
                commands.append(data)
        elif prop == "high_shelf_freq":
            self._high_shelf_freq = max(0, int(value))
            payload = self._high_shelf_freq.to_bytes(4, byteorder="big")
            for ch in self._channels:
                data = setHighShelf_Freq[:]
                data.append(ch - 1)
                data.extend(payload)
                commands.append(data)
        elif prop == "high_shelf_gain":
            self._high_shelf_gain = max(0, min(255, int(value)))
            for ch in self._channels:
                data = setHighShelf_Gain[:]
                data.append(ch - 1)
                data.append(self._high_shelf_gain)
                commands.append(data)
        elif prop == "high_shelf_q":
            self._high_shelf_q = max(0, min(255, int(value)))
            for ch in self._channels:
                data = setHighShelf_Q[:]
                data.append(ch - 1)
                data.append(self._high_shelf_q)
                commands.append(data)
        else:
            raise ValueError(f"Unsupported EQ property: {prop}")

        responses = await self._client.async_send_commands(commands)
        return responses[-1] if responses else ""

    # --- Properties (getters + legacy synchronous setters) ---

    @property
    def source(self) -> int:
        return self._source

    @source.setter
    def source(self, value: int) -> None:
        commands = self._build_source_commands(value)
        _LOGGER.debug(
            "Setting zone outputs %s to input %s", self._channels, self._source
        )
        for data in commands:
            send_tcp_command(data, self._host, self._port)

    @property
    def volume(self) -> float:
        return self._volume

    @volume.setter
    def volume(self, value: float) -> None:
        for data in self._build_volume_commands(value):
            send_tcp_command(data, self._host, self._port)

    @property
    def loudness(self) -> bool:
        return self._loudness

    @loudness.setter
    def loudness(self, value: bool) -> None:
        for data in self._build_loudness_commands(value):
            send_tcp_command(data, self._host, self._port)

    @property
    def bass(self) -> int:
        return self._bass

    @bass.setter
    def bass(self, value: int) -> None:
        for data in self._build_bass_commands(value):
            send_tcp_command(data, self._host, self._port)

    @property
    def treble(self) -> int:
        return self._treble

    @treble.setter
    def treble(self, value: int) -> None:
        for data in self._build_treble_commands(value):
            send_tcp_command(data, self._host, self._port)

    @property
    def low_shelf_freq(self) -> int:
        return self._low_shelf_freq

    @property
    def low_shelf_gain(self) -> int:
        return self._low_shelf_gain

    @property
    def low_shelf_q(self) -> int:
        return self._low_shelf_q

    @property
    def high_shelf_freq(self) -> int:
        return self._high_shelf_freq

    @property
    def high_shelf_gain(self) -> int:
        return self._high_shelf_gain

    @property
    def high_shelf_q(self) -> int:
        return self._high_shelf_q
