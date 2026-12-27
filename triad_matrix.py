import socket
import logging

from .matrix_commands import (
    setOutputToInput,
    setOutputVolume,
    setInputGain,
    getInputGain,
    setOutputLoudnessOn,
    setOutputLoudnessOff,
    setLowShelf_Freq,
    setLowShelf_Gain,
    setLowShelf_Q,
    setHighShelf_Freq,
    setHighShelf_Gain,
    setHighShelf_Q,
    setOutputBass,
    setOutputTreble)

_LOGGER = logging.getLogger(__name__)

def send_tcp_command(command, host, port):
    
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect((host, port))
    sock.settimeout(300)
    sock.setblocking(1)

    try:
        _LOGGER.warn("Sending " + command.hex())
        sock.sendall(command)
        data = sock.recv(1024)
        received = data.replace(b'\x00', b'').decode('utf-8', errors='ignore')
        _LOGGER.warn(f"Received: {received}")

    except socket.timeout:
        received = "Timeout occurred during data reception"
        _LOGGER.warn(received)
    except Exception as e:
        received = {e}
        _LOGGER.warn("Exception " + str(received))
    finally:
        sock.close()


    return received


class TriadMatrixOutputChannel(object):
# Represents an output channel of an Triad Audio Matrix

    def __init__(self, host, port, channel):
        self._host = host
        self._port = port
        self._channel = channel
        self._source = 0
        self._volume = 0

    @property
    def host(self):
        return self._host

    @property
    def port(self):
        return self._port

    @property
    def channel(self):
        return self._channel

    @property
    def source(self):
        return self._source

    @source.setter
    def source(self,value):
        self._source = value
        data = setOutputToInput[:]
        data.append(self._channel-1)
        
        if self._source == 0:
            # this disconnects the output
            # send an 8 for an 8 channel matrix
            data.append(16)
        else:
            data.append(self._source-1)
        _LOGGER.warn(f"Setting zone output {self._channel} to input {self._source}")
        send_tcp_command(data, self._host, self._port)
        return 1

    @source.deleter
    def source(self):
        del self._source

    @property
    def volume(self):
        return self._volume

    @volume.setter
    def volume(self,value):
        self._volume = value
        data = setOutputVolume[:]
        data.append(self._channel-1)

        new_volume = int(float(self._volume) * 160)
        data.append(new_volume)
        send_tcp_command(data, self._host, self._port)
        return 1

    @volume.deleter
    def volume(self):
        del self._volume
    
    @property
    def loudness(self):
        return getattr(self, "_loudness", False)

    @loudness.setter
    def loudness(self, value):
        self._loudness = value
        data = setOutputLoudnessOn[:] if value else setOutputLoudnessOff[:]
        data.append(self._channel - 1)
        send_tcp_command(data, self._host, self._port)
    
    # --- BASS ---
    @property
    def bass(self):
        return getattr(self, "_bass", 0)

    @bass.setter
    def bass(self, value):
        self._bass = int(value)
        data = setOutputBass[:]
        data.append(self._channel - 1)
        data.append(self._bass + 12)        
        send_tcp_command(data, self._host, self._port)
    
    # --- TREBLE ---
    @property
    def treble(self):
        return getattr(self, "_treble", 0)

    @treble.setter
    def treble(self, value):
        self._treble = int(value)
        data = setOutputTreble[:]
        data.append(self._channel - 1)
        data.append(self._treble + 12)
        send_tcp_command(data, self._host, self._port)

    # --- LOW SHELF ---
    @property
    def low_shelf_freq(self):
        return getattr(self, "_low_shelf_freq", 100) # Default placeholder

    @low_shelf_freq.setter
    def low_shelf_freq(self, value):
        self._low_shelf_freq = int(value)
        data = setLowShelf_Freq[:]
        data.append(self._channel - 1)
        data.append(self._low_shelf_freq)        
        send_tcp_command(data, self._host, self._port)

    @property
    def low_shelf_gain(self):
        return getattr(self, "_low_shelf_gain", 0)

    @low_shelf_gain.setter
    def low_shelf_gain(self, value):
        self._low_shelf_gain = int(value)
        data = setLowShelf_Gain[:]
        data.append(self._channel - 1)
        data.append(self._low_shelf_gain)
        
        send_tcp_command(data, self._host, self._port)

    @property
    def low_shelf_q(self):
        return getattr(self, "_low_shelf_q", 1)

    @low_shelf_q.setter
    def low_shelf_q(self, value):
        self._low_shelf_q = int(value)
        data = setLowShelf_Q[:]
        data.append(self._channel - 1)
        data.append(self._low_shelf_q)        
        #data.extend(self._low_shelf_q.to_bytes(1, byteorder='big'))
        send_tcp_command(data, self._host, self._port)        

    # --- HIGH SHELF ---
    @property
    def high_shelf_freq(self):
        return getattr(self, "_high_shelf_freq", 10000)

    @high_shelf_freq.setter
    def high_shelf_freq(self, value):
        self._high_shelf_freq = int(value)
        data = setHighShelf_Freq[:]
        data.append(self._channel - 1)
        data.extend(self._high_shelf_freq.to_bytes(4, byteorder='big'))
        send_tcp_command(data, self._host, self._port)

    @property
    def high_shelf_gain(self):
        return getattr(self, "_high_shelf_gain", 0)

    @high_shelf_gain.setter
    def high_shelf_gain(self, value):
        self._high_shelf_gain = int(value)
        data = setHighShelf_Gain[:]
        data.append(self._channel - 1)
        data.append(self._high_shelf_gain)
        #data.extend(self._high_shelf_gain.to_bytes(1, byteorder='big', signed=True))
        send_tcp_command(data, self._host, self._port)

    @property
    def high_shelf_q(self):
        return getattr(self, "_high_shelf_q", 1)

    @high_shelf_q.setter
    def high_shelf_q(self, value):
        self._high_shelf_q = int(value)
        data = setHighShelf_Q[:]
        data.append(self._channel - 1)
        data.append(self._high_shelf_q)
        #data.extend(self._high_shelf_q.to_bytes(1, byteorder='big'))
        send_tcp_command(data, self._host, self._port)
