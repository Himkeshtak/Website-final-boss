# Complete Backend System for Multi-Sensor Health Monitoring Dashboard
# Integrates MAX30102, MLX90614, and NEO-6M with advanced filtering
# Serves data via a functional WebSocket and a RESTful API
# Author: AI Assistant based on user-provided code
# Version: 2.0

# MicroPython standard libraries
import gc
import json
import math
import network
import select
import socket
import time
import uasyncio as asyncio
from machine import Pin, SoftI2C, UART

# Installed libraries (ensure these are on your Pico)
from max30102 import MAX30102, MAX30105_PULSE_AMP_MEDIUM
from micropyGPS import MicropyGPS
import array

# --- CONFIGURATION ---
WIFI_SSID = "Himkesh"  # <-- IMPORTANT: Change to your WiFi SSID
WIFI_PASSWORD = "q557qmue"  # <-- IMPORTANT: Change to your WiFi password
WEB_SERVER_PORT = 80

print("="*70)
print("🏥 ADVANCED HEALTH MONITORING BACKEND - Raspberry Pi Pico W")
print("="*70)
print("📡 Features: Real-time filtering, WebSocket & REST API, Dashboard integration")
print("🔧 Sensors: MLX90614 + NEO-6M + MAX30102")
print("="*70)


# --- ADVANCED SIGNAL PROCESSING ---
class AdvancedSignalProcessor:
    """Advanced signal processing with multiple filter techniques for MAX30102."""
    def __init__(self, sampling_rate=200):
        self.fs = sampling_rate
        self.buffer_size = int(self.fs * 4)  # 4-second analysis window
        self.red_buffer = array.array('f', [0.0] * self.buffer_size)
        self.ir_buffer = array.array('f', [0.0] * self.buffer_size)
        self.buffer_index = 0
        self.sample_count = 0

    def add_sample(self, red, ir):
        self.red_buffer[self.buffer_index] = float(red)
        self.ir_buffer[self.buffer_index] = float(ir)
        self.buffer_index = (self.buffer_index + 1) % self.buffer_size
        if self.sample_count < self.buffer_size:
            self.sample_count += 1

    def _remove_dc_component(self, signal):
        mean_val = sum(signal) / len(signal)
        return [x - mean_val for x in signal]

    def _butterworth_bandpass_filter(self, data):
        # This is a simplified IIR filter approximation, not a true Butterworth filter.
        # It's designed to be lightweight for MicroPython.
        # Frequency range: ~0.75Hz to ~3.5Hz (45-210 BPM)
        
        # High-pass component (remove low-frequency baseline drift)
        alpha_hp = 0.98
        hp_filtered = [0.0] * len(data)
        if len(data) > 1:
            hp_filtered[0] = data[0]
            for i in range(1, len(data)):
                hp_filtered[i] = alpha_hp * (hp_filtered[i-1] + data[i] - data[i-1])

        # Low-pass component (remove high-frequency noise)
        alpha_lp = 0.1
        lp_filtered = [0.0] * len(hp_filtered)
        if hp_filtered:
            lp_filtered[0] = hp_filtered[0]
            for i in range(1, len(hp_filtered)):
                lp_filtered[i] = alpha_lp * hp_filtered[i] + (1 - alpha_lp) * lp_filtered[i-1]
        
        return lp_filtered

    def _detect_peaks(self, signal):
        if len(signal) < 3:
            return []
        peaks = []
        mean_val = sum(signal) / len(signal)
        std_dev = math.sqrt(sum((x - mean_val) ** 2 for x in signal) / len(signal))
        threshold = mean_val + max(0.02, 0.4 * std_dev)
        
        min_interval = int(0.3 * self.fs)  # 0.3s refractory period
        last_peak = -min_interval

        for i in range(1, len(signal) - 1):
            if (signal[i] > signal[i-1] and signal[i] > signal[i+1] and
                signal[i] > threshold and (i - last_peak) > min_interval):
                peaks.append(i)
                last_peak = i
        return peaks

    def _calculate_heart_rate(self, peaks):
        if len(peaks) < 2:
            return None
        intervals = [(peaks[i] - peaks[i-1]) / self.fs for i in range(1, len(peaks))]
        valid_intervals = [i for i in intervals if 0.3 < i < 2.0]  # 30-200 BPM
        if not valid_intervals:
            return None
        avg_interval = sum(valid_intervals) / len(valid_intervals)
        bpm = int(60 / avg_interval)
        return bpm if 40 <= bpm <= 200 else None

    def _calculate_spo2(self, red_signal, ir_signal):
        try:
            red_dc = sum(red_signal) / len(red_signal)
            ir_dc = sum(ir_signal) / len(ir_signal)
            red_ac = max(red_signal) - min(red_signal)
            ir_ac = max(ir_signal) - min(ir_signal)
            
            if red_dc == 0 or ir_dc == 0 or ir_ac == 0 or red_ac == 0:
                return None

            r_value = (red_ac / ir_dc) / (ir_ac / red_dc)
            spo2 = 110 - 25 * r_value  # Common approximation formula for SpO2
            return max(70, min(100, int(spo2)))
        except Exception:
            return None

    def process_signals(self):
        if self.sample_count < int(self.fs * 2): # Need at least 2s of data
            return None

        # Create a copy of the current buffer for processing
        red_data = list(self.red_buffer)
        ir_data = list(self.ir_buffer)
        
        # Filtering pipeline
        red_filtered = self._remove_dc_component(red_data)
        ir_filtered = self._remove_dc_component(ir_data)
        red_filtered = self._butterworth_bandpass_filter(red_filtered)
        ir_filtered = self._butterworth_bandpass_filter(ir_filtered)
        
        # Calculations
        ir_peaks = self._detect_peaks(ir_filtered)
        heart_rate = self._calculate_heart_rate(ir_peaks)
        spo2 = self._calculate_spo2(red_filtered, ir_filtered)

        # Signal quality check based on raw signal amplitude
        red_avg = sum(red_data) / len(red_data) if red_data else 0
        ir_avg = sum(ir_data) / len(ir_data) if ir_data else 0
        if red_avg < 10000 or ir_avg < 10000:
            signal_quality = "Poor - Place finger on sensor"
        elif len(ir_peaks) < 3:
            signal_quality = "Fair - Searching for peaks"
        else:
            signal_quality = "Good"

        return {
            'heart_rate': heart_rate,
            'spo2': spo2,
            'signal_quality': signal_quality,
            'peaks_detected': len(ir_peaks),
        }

# --- SENSOR CLASSES ---
class MLX90614Sensor:
    """Wrapper for MLX90614 with error handling."""
    MLX90614_I2CADDR = 0x5A
    MLX90614_TA = 0x06
    MLX90614_TOBJ1 = 0x07

    def __init__(self, i2c):
        self.i2c = i2c

    def _read_temp_raw(self, register):
        try:
            data = self.i2c.readfrom_mem(self.address, register, 2)
            raw = (data[1] << 8) | data[0]
            return None if raw == 0 or raw == 0xFFFF else raw
        except Exception:
            return None

    def read_object_temp(self):
        # Retry logic for flaky sensors
        for _ in range(3):
            try:
                temp_data = self.i2c.readfrom_mem(self.MLX90614_I2CADDR, self.MLX90614_TOBJ1, 2)
                temp_raw = (temp_data[1] << 8) | temp_data[0]
                if temp_raw == 0: continue
                temp_c = (temp_raw * 0.02) - 273.15
                if -40 < temp_c < 150:
                    return round(temp_c, 2)
            except Exception:
                time.sleep_ms(20)
        return None

    def read_ambient_temp(self):
        for _ in range(3):
            try:
                temp_data = self.i2c.readfrom_mem(self.MLX90614_I2CADDR, self.MLX90614_TA, 2)
                temp_raw = (temp_data[1] << 8) | temp_data[0]
                if temp_raw == 0: continue
                temp_c = (temp_raw * 0.02) - 273.15
                if -40 < temp_c < 150:
                    return round(temp_c, 2)
            except Exception:
                time.sleep_ms(20)
        return None

class EnhancedGPSTracker:
    """Wrapper for NEO-6M GPS."""
    def __init__(self, uart_id=1, tx_pin=5, rx_pin=4, baud=9600):
        self.uart = UART(uart_id, baudrate=baud, tx=Pin(tx_pin), rx=Pin(rx_pin))
        self.gps = MicropyGPS()
        self.latest_data = {}

    async def update(self):
        while True:
            if self.uart.any():
                try:
                    data = self.uart.read()
                    for byte in data:
                        self.gps.update(chr(byte))
                except Exception:
                    pass
            await asyncio.sleep_ms(200)

    def get_location_data(self):
        if self.gps.valid and self.gps.latitude[0] != 0:
            lat_dd = self.gps.latitude[0] + self.gps.latitude[1] / 60
            lon_dd = self.gps.longitude[0] + self.gps.longitude[1] / 60
            if self.gps.latitude[2] == 'S': lat_dd = -lat_dd
            if self.gps.longitude[2] == 'W': lon_dd = -lon_dd
            
            return {
                'valid': True,
                'latitude': round(lat_dd, 6),
                'longitude': round(lon_dd, 6),
                'altitude': self.gps.altitude,
                'satellites_used': self.gps.satellites_in_use,
                'fix_quality': 'GPS Fix',
            }
        return {'valid': False, 'fix_quality': 'No Fix'}


# --- MAIN BACKEND APPLICATION ---
class HealthMonitoringBackend:
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(HealthMonitoringBackend, cls).__new__(cls)
            cls._instance.initialized = False
        return cls._instance

    def __init__(self):
        if self.initialized:
            return
        self.i2c = SoftI2C(sda=Pin(0), scl=Pin(1), freq=100000)
        self.temp_sensor = MLX90614Sensor(self.i2c)
        self.gps_tracker = EnhancedGPSTracker()
        self.signal_processor = AdvancedSignalProcessor(sampling_rate=100) # 100Hz is more stable on Pico
        self.pulse_sensor = None
        self.sensor_data = {}
        self.ws_clients = []
        self.initialized = True
        self.ip_address = None

    async def initialize_system(self):
        print("🔧 Initializing health monitoring backend...")
        self.ip_address = await self._connect_wifi()
        self._scan_i2c_devices()
        self._initialize_pulse_sensor()

    async def _connect_wifi(self):
        print(f"📶 Connecting to WiFi: {WIFI_SSID}")
        wlan = network.WLAN(network.STA_IF)
        wlan.active(True)
        wlan.connect(WIFI_SSID, WIFI_PASSWORD)
        
        for _ in range(10):
            if wlan.isconnected():
                ip = wlan.ifconfig()[0]
                print(f"✅ WiFi connected. IP: {ip}")
                print(f"🌐 Dashboard URL: http://{ip}")
                print(f"🔌 WebSocket URL: ws://{ip}/ws")
                return ip
            await asyncio.sleep(1)
            
        print("❌ WiFi connection failed")
        return None

    def _scan_i2c_devices(self):
        print("🔍 Scanning I2C bus...")
        try:
            devices = self.i2c.scan()
            print(f"📍 Found {len(devices)} I2C devices: {[hex(d) for d in devices]}")
        except Exception as e:
            print(f"❌ I2C scan error: {e}")

    def _initialize_pulse_sensor(self):
        try:
            self.pulse_sensor = MAX30102(i2c=self.i2c)
            self.pulse_sensor.setup_sensor(led_mode=2) # SPO2 mode
            self.pulse_sensor.set_sample_rate(100)
            self.pulse_sensor.set_pulse_width(411)
            self.pulse_sensor.set_active_leds_amplitude(MAX30105_PULSE_AMP_MEDIUM)
            print("✅ MAX30102 initialized.")
        except Exception as e:
            print(f"❌ MAX30102 initialization error: {e}")
            self.pulse_sensor = None

    async def collect_sensor_data(self):
        while True:
            # Pulse oximetry
            pulse_results = {}
            if self.pulse_sensor:
                try:
                    self.pulse_sensor.check()
                    while self.pulse_sensor.available():
                        red = self.pulse_sensor.pop_red_from_storage()
                        ir = self.pulse_sensor.pop_ir_from_storage()
                        self.signal_processor.add_sample(red, ir)

                    processed = self.signal_processor.process_signals()
                    if processed:
                        pulse_results = processed
                except Exception as e:
                    pulse_results = {'error': str(e)}

            # Temperature
            temp_results = {
                'ambient_c': self.temp_sensor.read_ambient_temp(),
                'object_c': self.temp_sensor.read_object_temp()
            }
            
            # GPS
            location_results = self.gps_tracker.get_location_data()
            
            self.sensor_data = {
                'timestamp': time.time(),
                'temperature': temp_results,
                'pulse': pulse_results,
                'location': location_results,
            }
            
            # Broadcast to WebSocket clients
            await self.broadcast(json.dumps(self.sensor_data))
            
            await asyncio.sleep(1) # Collect and broadcast every 1 second

    def add_ws_client(self, client):
        self.ws_clients.append(client)
        print(f"WebSocket client connected. Total clients: {len(self.ws_clients)}")

    def remove_ws_client(self, client):
        if client in self.ws_clients:
            self.ws_clients.remove(client)
        print(f"WebSocket client disconnected. Total clients: {len(self.ws_clients)}")

    async def broadcast(self, message):
        disconnected_clients = []
        for client in self.ws_clients:
            try:
                await client.send(message)
            except Exception:
                disconnected_clients.append(client)
        
        for client in disconnected_clients:
            self.remove_ws_client(client)
            
    def get_api_data(self):
        return json.dumps(self.sensor_data)

# --- WEB SERVER (WebSocket + REST API) ---
class WebServer:
    def __init__(self, backend):
        self.backend = backend

    async def handle_client(self, reader, writer):
        request_line = await reader.readline()
        try:
            method, path, _ = request_line.decode().split()
        except ValueError:
            await self.send_response(writer, 400, "Bad Request")
            return

        headers = {}
        while True:
            line = await reader.readline()
            if line == b'\r\n':
                break
            key, value = line.decode().strip().split(': ', 1)
            headers[key.lower()] = value

        if "upgrade" in headers and headers["upgrade"].lower() == "websocket":
            if path == "/ws":
                await self.handle_websocket(reader, writer, headers)
            else:
                await self.send_response(writer, 404, "Not Found")
        else:
            await self.handle_http_request(writer, path)

    async def handle_websocket(self, reader, writer, headers):
        import hashlib, ubinascii
        key = headers['sec-websocket-key']
        magic = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
        accept_key = ubinascii.b2a_base64(hashlib.sha1((key + magic).encode()).digest()).strip().decode()

        writer.write(b"HTTP/1.1 101 Switching Protocols\r\n")
        writer.write(b"Upgrade: websocket\r\n")
        writer.write(b"Connection: Upgrade\r\n")
        writer.write(f"Sec-WebSocket-Accept: {accept_key}\r\n".encode())
        writer.write(b"\r\n")
        await writer.drain()
        
        ws_client = WebSocketClient(reader, writer)
        self.backend.add_ws_client(ws_client)
        
        # Keep connection open to listen for client disconnect
        try:
            while True:
                # The first byte of a frame indicates frame type and FIN bit.
                # A client-side close frame usually starts with 0x88.
                first_byte = await reader.read(1)
                if not first_byte or first_byte == b'\x88':
                    break
                # Simple implementation only handles disconnect, not incoming messages.
                await reader.read(await ws_client.get_payload_length(first_byte))
        except (OSError, asyncio.CancelledError):
            pass
        finally:
            self.backend.remove_ws_client(ws_client)
            await writer.aclose()


    async def handle_http_request(self, writer, path):
        if path == "/api/health/current":
            response_data = self.backend.get_api_data()
            await self.send_response(writer, 200, "OK", "application/json", response_data)
        else:
            await self.send_response(writer, 404, "Not Found", "text/plain", "Endpoint not found")

    async def send_response(self, writer, code, status, content_type="text/plain", body=None):
        try:
            response = f"HTTP/1.1 {code} {status}\r\n"
            response += "Server: PicoW Health Monitor\r\n"
            response += "Access-Control-Allow-Origin: *\r\n"
            if body:
                response += f"Content-Type: {content_type}\r\n"
                response += f"Content-Length: {len(body)}\r\n"
            response += "Connection: close\r\n\r\n"
            if body:
                response += body
            
            writer.write(response.encode())
            await writer.drain()
        except Exception as e:
            print(f"Error sending response: {e}")
        finally:
            await writer.aclose()
            
class WebSocketClient:
    def __init__(self, reader, writer):
        self.reader = reader
        self.writer = writer
        
    async def send(self, data):
        # Frame format: FIN=1, opcode=1 (text), payload
        frame = bytearray([0x81])
        length = len(data)
        if length <= 125:
            frame.append(length)
        elif length < 65536:
            frame.append(126)
            frame.extend(length.to_bytes(2, 'big'))
        else:
            frame.append(127)
            frame.extend(length.to_bytes(8, 'big'))
        
        self.writer.write(frame)
        self.writer.write(data.encode())
        await self.writer.drain()

    async def get_payload_length(self, first_byte):
        # A simple parser for incoming frames to read them off the buffer,
        # even if we don't process them. This is needed to detect disconnects.
        has_mask = (first_byte[0] & 0x80) >> 7
        payload_len = first_byte[0] & 0x7F
        
        if payload_len == 126:
            payload_len = int.from_bytes(await self.reader.read(2), 'big')
        elif payload_len == 127:
            payload_len = int.from_bytes(await self.reader.read(8), 'big')

        if has_mask:
            await self.reader.read(4) # Discard mask key
            
        return payload_len

# --- MAIN EXECUTION ---
async def main():
    backend = HealthMonitoringBackend()
    await backend.initialize_system()
    
    if backend.ip_address is None:
        print("Halting due to no network connection.")
        return

    web_server = WebServer(backend)
    
    print(f"🚀 Starting web server on port {WEB_SERVER_PORT}...")
    server = await asyncio.start_server(web_server.handle_client, "0.0.0.0", WEB_SERVER_PORT)
    
    # Start sensor data collection loops
    asyncio.create_task(backend.collect_sensor_data())
    asyncio.create_task(backend.gps_tracker.update())
    
    # Keep the server running
    while True:
        await asyncio.sleep(60)
        gc.collect()
        print(f"Memory free: {gc.mem_free()} bytes")

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n🛑 Program stopped by user.")