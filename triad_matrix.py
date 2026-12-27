"""Async TCP client and channel abstraction for the Triad AMS 16x16 Audio Matrix."""

import asyncio
import logging
import socket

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

    async def async_send_command(self, command: bytes | bytearray) -> str:
        """Send a command to the Triad matrix without blocking the event loop."""
        async with self._lock:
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


class TriadMatrixOutputChannel:
    """Represents an output channel of a Triad Audio Matrix."""

    def __init__(
        self,
        host: str,
        port: int,
        channel: int,
        client: TriadMatrixClient | None = None,
    ) -> None:
        self._host = host
        self._port = port
        self._channel = int(channel)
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
        return self._channel

    def _build_source_command(self, value: int) -> bytearray:
        source_val = max(0, min(16, int(value)))
        self._source = source_val
        data = setOutputToInput[:]
        data.append(self._channel - 1)
        if source_val == 0:
            # 16 disconnects the output on a 16-channel matrix (8 on an 8-channel matrix)
            data.append(16)
        else:
            data.append(source_val - 1)
        return data

    def _build_volume_command(self, value: float) -> bytearray:
        clamped = max(0.0, min(1.0, float(value)))
        self._volume = clamped
        data = setOutputVolume[:]
        data.append(self._channel - 1)
        new_volume = max(0, min(160, int(round(clamped * 160))))
        data.append(new_volume)
        return data

    def _build_loudness_command(self, value: bool) -> bytearray:
        self._loudness = bool(value)
        data = setOutputLoudnessOn[:] if self._loudness else setOutputLoudnessOff[:]
        data.append(self._channel - 1)
        return data

    def _build_bass_command(self, value: int) -> bytearray:
        clamped = max(-12, min(12, int(value)))
        self._bass = clamped
        data = setOutputBass[:]
        data.append(self._channel - 1)
        # Triad AMS 16 bass range is 0x00 (-12 dB) .. 0x18 (0 dB) .. 0x30 (+12 dB) in 0.5 dB steps
        data.append((clamped + 12) * 2)
        return data

    def _build_treble_command(self, value: int) -> bytearray:
        clamped = max(-12, min(12, int(value)))
        self._treble = clamped
        data = setOutputTreble[:]
        data.append(self._channel - 1)
        # Triad AMS 16 treble range is 0x00 (-12 dB) .. 0x18 (0 dB) .. 0x30 (+12 dB) in 0.5 dB steps
        data.append((clamped + 12) * 2)
        return data

    # --- Async hardware setters (preferred inside Home Assistant) ---

    async def async_set_source(self, value: int) -> str:
        data = self._build_source_command(value)
        _LOGGER.debug("Setting zone output %s to input %s", self._channel, self._source)
        return await self._client.async_send_command(data)

    async def async_set_volume(self, value: float) -> str:
        data = self._build_volume_command(value)
        return await self._client.async_send_command(data)

    async def async_set_loudness(self, value: bool) -> str:
        data = self._build_loudness_command(value)
        return await self._client.async_send_command(data)

    async def async_set_bass(self, value: int) -> str:
        data = self._build_bass_command(value)
        return await self._client.async_send_command(data)

    async def async_set_treble(self, value: int) -> str:
        data = self._build_treble_command(value)
        return await self._client.async_send_command(data)

    async def async_set_eq_property(self, prop: str, value: int) -> str:
        """Set an EQ property asynchronously by attribute name."""
        if prop == "bass":
            return await self.async_set_bass(value)
        if prop == "treble":
            return await self.async_set_treble(value)
        if prop == "low_shelf_freq":
            self._low_shelf_freq = max(0, int(value))
            data = setLowShelf_Freq[:]
            data.append(self._channel - 1)
            data.extend(self._low_shelf_freq.to_bytes(4, byteorder="big"))
            return await self._client.async_send_command(data)
        if prop == "low_shelf_gain":
            self._low_shelf_gain = max(0, min(255, int(value)))
            data = setLowShelf_Gain[:]
            data.append(self._channel - 1)
            data.append(self._low_shelf_gain)
            return await self._client.async_send_command(data)
        if prop == "low_shelf_q":
            self._low_shelf_q = max(0, min(255, int(value)))
            data = setLowShelf_Q[:]
            data.append(self._channel - 1)
            data.append(self._low_shelf_q)
            return await self._client.async_send_command(data)
        if prop == "high_shelf_freq":
            self._high_shelf_freq = max(0, int(value))
            data = setHighShelf_Freq[:]
            data.append(self._channel - 1)
            data.extend(self._high_shelf_freq.to_bytes(4, byteorder="big"))
            return await self._client.async_send_command(data)
        if prop == "high_shelf_gain":
            self._high_shelf_gain = max(0, min(255, int(value)))
            data = setHighShelf_Gain[:]
            data.append(self._channel - 1)
            data.append(self._high_shelf_gain)
            return await self._client.async_send_command(data)
        if prop == "high_shelf_q":
            self._high_shelf_q = max(0, min(255, int(value)))
            data = setHighShelf_Q[:]
            data.append(self._channel - 1)
            data.append(self._high_shelf_q)
            return await self._client.async_send_command(data)
        raise ValueError(f"Unsupported EQ property: {prop}")

    # --- Properties (getters + legacy synchronous setters) ---

    @property
    def source(self) -> int:
        return self._source

    @source.setter
    def source(self, value: int) -> None:
        data = self._build_source_command(value)
        _LOGGER.debug("Setting zone output %s to input %s", self._channel, self._source)
        send_tcp_command(data, self._host, self._port)

    @property
    def volume(self) -> float:
        return self._volume

    @volume.setter
    def volume(self, value: float) -> None:
        data = self._build_volume_command(value)
        send_tcp_command(data, self._host, self._port)

    @property
    def loudness(self) -> bool:
        return self._loudness

    @loudness.setter
    def loudness(self, value: bool) -> None:
        data = self._build_loudness_command(value)
        send_tcp_command(data, self._host, self._port)

    @property
    def bass(self) -> int:
        return self._bass

    @bass.setter
    def bass(self, value: int) -> None:
        data = self._build_bass_command(value)
        send_tcp_command(data, self._host, self._port)

    @property
    def treble(self) -> int:
        return self._treble

    @treble.setter
    def treble(self, value: int) -> None:
        data = self._build_treble_command(value)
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
