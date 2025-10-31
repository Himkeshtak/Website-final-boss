
# Complete Backend System for Multi-Sensor Health Monitoring Dashboard
# Integrates MAX30102, MLX90614, and NEO-6M with advanced filtering
# Real-time WebSocket API for frontend dashboard integration

from machine import Pin, SoftI2C, UART, Timer
import time
import json
import network
import socket
import select
import gc
from micropyGPS import MicropyGPS
from max30102 import MAX30102, MAX30105_PULSE_AMP_MEDIUM
import math
import array

print("="*70)
print("🏥 ADVANCED HEALTH MONITORING BACKEND - Raspberry Pi Pico W")
print("="*70)
print("📡 Features: Real-time filtering, WebSocket API, Dashboard integration")
print("🔧 Sensors: MLX90614 + NEO-6M + MAX30102 with advanced signal processing")
print("="*70)

class AdvancedSignalProcessor:
    """Advanced signal processing with multiple filter techniques"""

    def __init__(self, sampling_rate=200):
        # Use 200 Hz by default (reasonable balance between throughput and processing on Pico)
        self.fs = sampling_rate
        # Use a 4-second analysis window (common for reliable BPM detection)
        self.buffer_size = int(self.fs * 4)
        self.red_buffer = array.array('f', [0.0] * self.buffer_size)
        self.ir_buffer = array.array('f', [0.0] * self.buffer_size)
        self.buffer_index = 0
        self.sample_count = 0  # total samples currently stored (<= buffer_size)
        self.filtered_data = array.array('f', [0.0] * 100)

        # Filter parameters
        self.ma_window = 4  # Moving average window (shorter smoother)
        self.peak_threshold = None  # dynamic threshold computed per-window

        # Heart rate calculation
        self.last_peaks = []
        self.heart_rate = 0
        self.spo2 = 0

    def add_sample(self, red, ir):
        """Add new sample to circular buffers"""
        self.red_buffer[self.buffer_index] = float(red)
        self.ir_buffer[self.buffer_index] = float(ir)
        self.buffer_index = (self.buffer_index + 1) % self.buffer_size
        if self.sample_count < self.buffer_size:
            self.sample_count += 1

    def remove_dc_component(self, signal):
        """Remove DC offset from signal"""
        mean_val = sum(signal) / len(signal)
        return [x - mean_val for x in signal]

    def butterworth_bandpass_filter(self, data):
        """Simplified Butterworth-like bandpass filter for MicroPython"""
        # Frequency range: 0.75Hz to 3.5Hz (45-210 BPM)
        filtered = []

        # Simple implementation of bandpass filtering
        # High-pass component (remove very low frequencies)
        alpha_hp = 0.99  # High-pass filter coefficient
        hp_prev = 0
        hp_filtered = []

        for sample in data:
            hp_current = alpha_hp * (hp_prev + sample - (hp_filtered[-1] if hp_filtered else 0))
            hp_filtered.append(hp_current)
            hp_prev = sample

        # Low-pass component (remove high frequencies)
        alpha_lp = 0.1  # Low-pass filter coefficient
        lp_filtered = []
        lp_prev = hp_filtered[0] if hp_filtered else 0

        for sample in hp_filtered:
            lp_current = alpha_lp * sample + (1 - alpha_lp) * lp_prev
            lp_filtered.append(lp_current)
            lp_prev = lp_current

        return lp_filtered

    def moving_average_filter(self, data, window=None):
        """Apply moving average filter"""
        if window is None:
            window = self.ma_window

        filtered = []
        for i in range(len(data)):
            start = max(0, i - window + 1)
            end = i + 1
            avg = sum(data[start:end]) / (end - start)
            filtered.append(avg)

        return filtered

    def normalize_amplitude(self, signal):
        """Normalize signal amplitude to 0-1 range"""
        if not signal:
            return signal

        min_val = min(signal)
        max_val = max(signal)

        if max_val == min_val:
            return [0.5] * len(signal)

        return [(x - min_val) / (max_val - min_val) for x in signal]

    def detect_peaks(self, signal):
        """Enhanced peak detection algorithm"""
        if len(signal) < 3:
            return []
        peaks = []
        mean_val = sum(signal) / len(signal)
        # estimate std deviation
        var = sum((x - mean_val) ** 2 for x in signal) / len(signal)
        std = math.sqrt(var)
        # dynamic threshold: mean + k*std (k tuned)
        threshold = mean_val + max(0.02, 0.4 * std)

        # enforce a refractory period to avoid multiple detections per beat
        min_interval = int(0.4 * self.fs)  # 0.4 seconds
        last_peak = -min_interval

        for i in range(1, len(signal) - 1):
            if (
                signal[i] > signal[i-1]
                and signal[i] > signal[i+1]
                and signal[i] > threshold
                and (i - last_peak) > min_interval
            ):
                peaks.append(i)
                last_peak = i

        return peaks

    def calculate_heart_rate(self, peaks, signal_length):
        """Calculate heart rate from peaks"""
        if len(peaks) < 2:
            return None

        # Calculate intervals between peaks
        intervals = []
        for i in range(1, len(peaks)):
            interval = (peaks[i] - peaks[i-1]) / self.fs  # Convert to seconds
            if 0.4 < interval < 2.0:  # Valid heart rate range
                intervals.append(interval)

        if not intervals:
            return None

        # Calculate average interval and convert to BPM
        avg_interval = sum(intervals) / len(intervals)
        bpm = int(60 / avg_interval)

        # Sanity check
        return bpm if 40 <= bpm <= 200 else None

    def calculate_spo2(self, red_data, ir_data):
        """Calculate SpO2 using ratio of ratios method"""
        if not red_data or not ir_data or len(red_data) != len(ir_data):
            return None

        # Remove DC component to estimate AC
        try:
            red_dc = sum(red_data) / len(red_data)
            ir_dc = sum(ir_data) / len(ir_data)

            red_ac = max(red_data) - min(red_data)
            ir_ac = max(ir_data) - min(ir_data)
        except Exception:
            return None

        if red_dc == 0 or ir_dc == 0 or ir_ac == 0:
            return None

        # R = (AC_red/DC_red) / (AC_ir/DC_ir)
        try:
            r_value = (red_ac / red_dc) / (ir_ac / ir_dc)
        except Exception:
            return None

        # Use an empirical calibration (linear approx) tuned commonly
        # Use a calibration similar to lightweight algorithms: SpO2 = 104 - 17 * R
        spo2 = 104 - 17 * r_value
        try:
            spo2 = int(round(spo2))
        except Exception:
            return None

        if spo2 < 50 or spo2 > 100:
            return None

        return max(70, min(100, spo2))

    def process_signals(self):
        """Process current buffer data with full filter chain"""
        # Require minimum samples before processing (use 2 seconds worth of data)
        min_required = int(self.fs * 2)
        if self.sample_count < min_required:
            return None

        # Get recent data (last recent_size samples) up to buffer_size
        recent_size = min(self.buffer_size, self.sample_count)
        start_idx = (self.buffer_index - recent_size) % self.buffer_size

        red_data = []
        ir_data = []

        for i in range(recent_size):
            idx = (start_idx + i) % self.buffer_size
            red_data.append(self.red_buffer[idx])
            ir_data.append(self.ir_buffer[idx])

        # Apply filter chain
        # Step 1: Remove DC component
        red_filtered = self.remove_dc_component(red_data)
        ir_filtered = self.remove_dc_component(ir_data)
        # Step 2: Butterworth bandpass filter
        red_filtered = self.butterworth_bandpass_filter(red_filtered)
        ir_filtered = self.butterworth_bandpass_filter(ir_filtered)

        # Step 3: Moving average smoothing
        red_filtered = self.moving_average_filter(red_filtered)
        ir_filtered = self.moving_average_filter(ir_filtered)

        # Step 4: Amplitude normalization
        red_normalized = self.normalize_amplitude(red_filtered)
        ir_normalized = self.normalize_amplitude(ir_filtered)

        # Step 5: Peak detection and heart rate calculation
        ir_peaks = self.detect_peaks(ir_normalized)
        heart_rate = self.calculate_heart_rate(ir_peaks, len(ir_normalized))

        # Step 6: SpO2 calculation (use filtered signals for AC/DC estimate)
        try:
            spo2 = self.calculate_spo2(red_filtered, ir_filtered)
        except Exception:
            spo2 = None

        # Calculate signal quality
        red_avg = sum(red_data) / len(red_data)
        ir_avg = sum(ir_data) / len(ir_data)

        if red_avg > 50000 and ir_avg > 50000:
            signal_quality = "Excellent"
        elif red_avg > 20000 and ir_avg > 20000:
            signal_quality = "Good"
        elif red_avg > 10000 and ir_avg > 10000:
            signal_quality = "Fair"
        else:
            signal_quality = "Poor - Place finger on sensor"

        return {
            'heart_rate': heart_rate,
            'spo2': spo2,
            'signal_quality': signal_quality,
            'red_amplitude': int(red_avg),
            'ir_amplitude': int(ir_avg),
            'peaks_detected': len(ir_peaks)
        }

class MLX90614Sensor:
    """Enhanced MLX90614 with error handling"""

    MLX90614_I2CADDR = 0x5A
    MLX90614_TA = 0x06
    MLX90614_TOBJ1 = 0x07

    def __init__(self, i2c):
        self.i2c = i2c
        self.address = self.MLX90614_I2CADDR

    def _read_temp_raw(self, register):
        # Retry several times because MLX90614 sometimes NACKs or returns 0xFFFF/0 briefly
        attempts = 6
        for attempt in range(1, attempts + 1):
            try:
                data = None
                # Some modules return 3 bytes (LSB, MSB, PEC). Try 3 first.
                try:
                    data = self.i2c.readfrom_mem(self.address, register, 3)
                except Exception:
                    # Fallback to 2-byte read
                    try:
                        data = self.i2c.readfrom_mem(self.address, register, 2)
                    except Exception:
                        data = None

                if data and len(data) >= 2:
                    raw = (data[1] << 8) | data[0]
                    # Detect obviously invalid reads
                    if raw == 0xFFFF or raw == 0:
                        print(f"⚠️  MLX90614 invalid raw read: 0x{raw:04X} (attempt {attempt}/{attempts})")
                        # small delay and retry
                        try:
                            time.sleep(0.10)
                        except Exception:
                            pass
                        continue
                    # Successful valid raw value
                    return raw
                else:
                    # No data or short read; give device time and retry
                    if attempt % 2 == 0:
                        # print every couple attempts to avoid log spam
                        print(f"⚠️  MLX90614 read returned no data (attempt {attempt}/{attempts})")
                    try:
                        time.sleep(0.10)
                    except Exception:
                        pass
                    continue

            except Exception as e:
                # Log the exception to help troubleshooting
                print(f"⚠️  MLX90614 read exception on attempt {attempt}: {e}")
                try:
                    time.sleep(0.10)
                except Exception:
                    pass
                continue

        # All attempts failed
        return None

    def read_ambient_temp(self):
        raw = self._read_temp_raw(self.MLX90614_TA)
        if raw is None:
            return None
        try:
            temp_c = (raw * 0.02) - 273.15
        except Exception:
            return None
        # Validate temperature range
        if temp_c < -40 or temp_c > 150:
            # suspicious reading
            print(f"⚠️  MLX90614 ambient raw={raw} -> temp={temp_c:.2f}C out of range")
            return None
        return round(temp_c, 2)

    def read_object_temp(self):
        raw = self._read_temp_raw(self.MLX90614_TOBJ1)
        if raw is None:
            return None
        try:
            temp_c = (raw * 0.02) - 273.15
        except Exception:
            return None
        if temp_c < -40 or temp_c > 150:
            print(f"⚠️  MLX90614 object raw={raw} -> temp={temp_c:.2f}C out of range")
            return None
        return round(temp_c, 2)

class EnhancedGPSTracker:
    """Enhanced GPS with location history and accuracy metrics"""

    def __init__(self, uart_id=1, tx_pin=5, rx_pin=4, baud=9600):
        self.uart = UART(uart_id, baudrate=baud, tx=Pin(tx_pin), rx=Pin(rx_pin))
        self.gps = MicropyGPS()
        self.location_history = []
        self.max_history = 10
        self.sentences_received = 0
        self.fix_quality = 0

    def update(self):
        if self.uart.any():
            try:
                data = self.uart.read()
                for byte in data:
                    stat = self.gps.update(chr(byte))
                    if stat:
                        self.sentences_received += 1
                        if self.gps.valid and self.gps.latitude[0] != 0:
                            self._update_location_history()
            except:
                pass

    def _update_location_history(self):
        lat_dd = self.gps.latitude[0] + (self.gps.latitude[1] / 60)
        lon_dd = self.gps.longitude[0] + (self.gps.longitude[1] / 60)
        if self.gps.latitude[2] == 'S':
            lat_dd = -lat_dd
        if self.gps.longitude[2] == 'W':
            lon_dd = -lon_dd

        location = {
            'lat': round(lat_dd, 6),
            'lon': round(lon_dd, 6),
            'timestamp': time.time(),
            'accuracy': self.gps.hdop or 999
        }

        self.location_history.append(location)
        if len(self.location_history) > self.max_history:
            self.location_history.pop(0)

    def get_current_location(self):
        if self.location_history:
            return self.location_history[-1]
        return None

    def get_location_data(self):
        current = self.get_current_location()
        return {
            'valid': self.gps.valid,
            'latitude': current['lat'] if current else None,
            'longitude': current['lon'] if current else None,
            'altitude': self.gps.altitude,
            'speed_kmh': round(self.gps.speed[0] * 1.852, 2) if self.gps.speed[0] else 0,
            'satellites_used': self.gps.satellites_in_use,
            'satellites_visible': len(self.gps.satellite_data),
            'hdop': self.gps.hdop,
            'time_utc': f"{self.gps.timestamp[0]:02d}:{self.gps.timestamp[1]:02d}:{self.gps.timestamp[2]:05.2f}",
            'date': f"{self.gps.date[2]:04d}-{self.gps.date[1]:02d}-{self.gps.date[0]:02d}",
            'fix_quality': 'GPS Fix' if self.gps.valid else 'No Fix',
            'accuracy_m': current['accuracy'] if current else 999,
            'location_history': self.location_history[-5:] if self.location_history else []
        }

class WebSocketServer:
    """WebSocket server for real-time dashboard communication"""

    def __init__(self, port=80):
        self.port = port
        self.socket = None
        self.clients = []

    def start(self):
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.socket.bind(('0.0.0.0', self.port))
        self.socket.listen(5)
        self.socket.setblocking(False)
        print(f"✅ WebSocket server started on port {self.port}")

    def handle_connections(self):
        try:
            ready = select.select([self.socket], [], [], 0)
            if ready[0]:
                client, addr = self.socket.accept()
                client.setblocking(False)
                self.clients.append(client)
                print(f"📱 Client connected from {addr}")
        except:
            pass

    def broadcast_data(self, data):
        """Broadcast data to all connected clients"""
        if not self.clients:
            return

        # NOTE: This class currently sends plain HTTP responses with JSON.
        # It does not implement the WebSocket protocol handshake/framing required
        # by browser WebSocket clients. If you're connecting from a browser via
        # new WebSocket(wsUrl) the handshake will fail. Use the REST API on port
        # 8080 or implement a WebSocket handshake/server.
        print("⚠️  broadcast_data: sending JSON over plain socket (not real WebSocket frames)")

        json_data = json.dumps(data)
        http_response = f"""HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nAccess-Control-Allow-Origin: *\r\nAccess-Control-Allow-Methods: GET, POST, OPTIONS\r\nAccess-Control-Allow-Headers: Content-Type\r\nContent-Length: {len(json_data)}\r\n\r\n{json_data}"""

        disconnected_clients = []
        for client in self.clients:
            try:
                client.send(http_response.encode())
            except:
                disconnected_clients.append(client)

        # Remove disconnected clients
        for client in disconnected_clients:
            self.clients.remove(client)
            try:
                client.close()
            except:
                pass

class HealthMonitoringBackend:
    """Main backend system with dashboard integration"""

    def __init__(self, wifi_ssid=None, wifi_password=None):
        self.wifi_ssid = wifi_ssid
        self.wifi_password = wifi_password
        # Initialize I2C and sensors
        # Use 100kHz for better compatibility with MLX90614 modules (some nodes are flaky at 400kHz)
        self.i2c = SoftI2C(sda=Pin(0), scl=Pin(1), freq=100000)
        self.temp_sensor = MLX90614Sensor(self.i2c)

        # Initialize MAX30102 with advanced signal processing
        self.pulse_sensor = None
        self.signal_processor = AdvancedSignalProcessor(sampling_rate=200)
        self.pulse_initialized = False

        # Initialize GPS
        self.gps_tracker = EnhancedGPSTracker()

        # Initialize WebSocket server
        self.websocket_server = WebSocketServer(port=80)

        # Data storage
        self.sensor_data = {
            'timestamp': 0,
            'temperature': {},
            'pulse': {},
            'location': {},
            'system': {}
        }

        # Monitoring state
        self.reading_count = 0
        self.start_time = time.time()
        self.is_monitoring = False

        # Initialize system
        self._initialize_system()

    def _initialize_system(self):
        """Initialize all system components"""
        print("🔧 Initializing health monitoring backend...")

        # Connect to WiFi if credentials were provided
        if self.wifi_ssid:
            self._connect_wifi()

        # Scan I2C devices and initialize sensors
        self._scan_i2c_devices()
        self._initialize_pulse_sensor()

        # Start WebSocket server (note: this is a simple HTTP socket in this file,
        # it doesn't implement the full WebSocket handshake — use REST API on port 8080
        # from the frontend or implement a proper WebSocket handshake)
        self.websocket_server.start()

        print("✅ Backend initialization complete!")

    def _connect_wifi(self):
        """Connect to WiFi network (wrapped and tolerant)"""
        try:
            print(f"📶 Connecting to WiFi: {self.wifi_ssid}")
            wlan = network.WLAN(network.STA_IF)
            wlan.active(True)
            # If password is None, pass empty string
            wlan.connect(self.wifi_ssid, self.wifi_password or "")

            timeout = 10
            while timeout > 0:
                status = wlan.status()
                # status < 0 -> error, status >=3 -> connected
                if status < 0 or status >= 3:
                    break
                timeout -= 1
                time.sleep(1)

            if wlan.status() == 3:
                try:
                    ip = wlan.ifconfig()[0]
                    print(f"✅ Connected to WiFi. IP: {ip}")
                    print(f"🌐 Dashboard URL: http://{ip}")
                except Exception:
                    print("✅ Connected to WiFi (could not read IP)")
                return True
            else:
                print("❌ WiFi connection failed")
                return False
        except Exception as e:
            print(f"❌ WiFi connect error: {e}")
            return False

    def _scan_i2c_devices(self):
        """Scan and identify I2C devices"""
        print("🔍 Scanning I2C bus...")
        try:
            devices = self.i2c.scan()
            print(f"📍 Found {len(devices)} I2C devices:")
            for device in devices:
                name = "Unknown"
                if device == 0x5A:
                    name = "MLX90614 (Temperature)"
                elif device == 0x57:
                    name = "MAX30102 (Pulse Oximeter)"
                print(f"   • 0x{device:02X} - {name}")
        except Exception as e:
            print(f"❌ I2C scan error: {e}")

    def _initialize_pulse_sensor(self):
        """Initialize MAX30102 with enhanced configuration"""
        # Create sensor instance and show I2C devices for debugging
        print("🔧 Attempting to initialize MAX30102...")
        devices = []
        try:
            devices = self.i2c.scan()
        except Exception as e:
            print(f"❌ I2C scan failed during MAX30102 init: {e}")

        try:
            print(f"📍 I2C devices found: {[hex(d) for d in devices]}")

            # Construct the sensor object (driver may differ between boards)
            try:
                self.pulse_sensor = MAX30102(i2c=self.i2c)
            except Exception as e:
                print(f"❌ Failed to construct MAX30102 instance: {e}")
                return False

            # Check reported address when available
            try:
                sensor_addr = getattr(self.pulse_sensor, 'i2c_address', None)
                if sensor_addr is None:
                    sensor_addr = getattr(self.pulse_sensor, 'address', None)
                if sensor_addr is not None and sensor_addr not in devices:
                    print(f"⚠️  MAX30102 reported address {hex(sensor_addr)} not present in I2C scan -> check wiring")
            except Exception:
                pass

            # Try part id check if available
            try:
                if getattr(self.pulse_sensor, 'check_part_id', None):
                    try:
                        if not self.pulse_sensor.check_part_id():
                            print("⚠️  MAX30102 part ID mismatch (driver returned False)")
                    except Exception as e:
                        print(f"⚠️  check_part_id raised: {e}")
            except Exception:
                pass

            # Guarded configuration calls (not all drivers expose same API)
            try:
                if getattr(self.pulse_sensor, 'setup_sensor', None):
                    self.pulse_sensor.setup_sensor()
                if getattr(self.pulse_sensor, 'set_sample_rate', None):
                    try:
                        # Use 200 Hz sampling (common and stable for MAX30102)
                        self.pulse_sensor.set_sample_rate(200)
                    except Exception:
                        pass
                if getattr(self.pulse_sensor, 'set_fifo_average', None):
                    try:
                        # Use a small FIFO average to reduce latency but keep SNR
                        self.pulse_sensor.set_fifo_average(4)
                    except Exception:
                        pass
                if getattr(self.pulse_sensor, 'set_active_leds_amplitude', None):
                    try:
                        self.pulse_sensor.set_active_leds_amplitude(MAX30105_PULSE_AMP_MEDIUM)
                    except Exception:
                        pass

                # Clear existing FIFO data if API available
                time.sleep(0.1)
                cleared = 0
                if getattr(self.pulse_sensor, 'available', None):
                    while self.pulse_sensor.available():
                        # support different pop method names
                        if getattr(self.pulse_sensor, 'pop_red_from_storage', None):
                            try:
                                self.pulse_sensor.pop_red_from_storage()
                                self.pulse_sensor.pop_ir_from_storage()
                                cleared += 1
                            except Exception:
                                break
                        elif getattr(self.pulse_sensor, 'get_fifo', None):
                            try:
                                _ = self.pulse_sensor.get_fifo()
                                cleared += 1
                            except Exception:
                                break
                        else:
                            break
                print(f"♻️  Cleared ~{cleared} pending FIFO reads (if supported)")

                self.pulse_initialized = True
                print("✅ MAX30102 initialization attempted (see warnings above if any)")
                return True

            except Exception as e:
                print(f"❌ MAX30102 configuration error: {e}")
                return False

        except Exception as e:
            print(f"❌ MAX30102 initialization error: {e}")
            return False

    def _collect_sensor_data(self):
        """Collect data from all sensors with advanced processing"""
        timestamp = time.time()

        # Temperature data
        try:
            # Read temps with diagnostics
            ambient = self.temp_sensor.read_ambient_temp()
            object_temp = self.temp_sensor.read_object_temp()

            # Print raw diagnostic if values suspicious or missing
            if ambient is None or object_temp is None:
                print(f"⚠️  MLX90614 read: ambient={ambient}, object={object_temp}")

            diff = None
            try:
                if (object_temp is not None) and (ambient is not None):
                    diff = round(object_temp - ambient, 2)
            except Exception:
                diff = None

            status = 'Unknown'
            if ambient is not None:
                status = 'Normal' if 20 <= ambient <= 35 else 'Abnormal'

            self.sensor_data['temperature'] = {
                'ambient_c': ambient,
                'object_c': object_temp,
                'difference_c': diff,
                'status': status,
                'timestamp': timestamp
            }
        except Exception as e:
            self.sensor_data['temperature'] = {'error': str(e), 'timestamp': timestamp}

        # Pulse oximetry data with advanced signal processing
        if self.pulse_initialized:
            try:
                # Collect all available FIFO samples (capped) for signal processor
                samples_added = 0
                max_reads = 200  # avoid infinite loops

                # Poll the sensor for a short burst to gather more samples (helps when main loop sleeps)
                burst_ms = 300
                start_ms = time.ticks_ms()
                while time.ticks_diff(time.ticks_ms(), start_ms) < burst_ms and samples_added < max_reads:
                    try:
                        # Move FIFO -> storage
                        try:
                            self.pulse_sensor.check()
                        except Exception:
                            pass

                        # Drain available storage
                        while getattr(self.pulse_sensor, 'available', lambda: False)() and samples_added < max_reads:
                            try:
                                red = self.pulse_sensor.pop_red_from_storage()
                                ir = self.pulse_sensor.pop_ir_from_storage()
                            except Exception:
                                break

                            if red is not None and ir is not None:
                                # Add as floats to the processor
                                try:
                                    self.signal_processor.add_sample(float(red), float(ir))
                                except Exception:
                                    # fallback to int if float array not supported
                                    try:
                                        self.signal_processor.red_buffer[self.signal_processor.buffer_index] = red
                                        self.signal_processor.ir_buffer[self.signal_processor.buffer_index] = ir
                                        self.signal_processor.buffer_index = (self.signal_processor.buffer_index + 1) % self.signal_processor.buffer_size
                                    except Exception:
                                        pass
                                samples_added += 1

                    except Exception:
                        # small delay before retrying the burst loop
                        try:
                            time.sleep(0.01)
                        except Exception:
                            pass

                # Diagnostic: show how many samples were added this cycle
                if samples_added:
                    print(f"🔁 Added {samples_added} new MAX30102 samples to processor (buffer_index={self.signal_processor.buffer_index})")

                # Process signals with advanced filtering
                pulse_results = self.signal_processor.process_signals()

                if pulse_results:
                    self.sensor_data['pulse'] = {
                        'heart_rate_bpm': pulse_results['heart_rate'],
                        'spo2_percent': pulse_results['spo2'],
                        'signal_quality': pulse_results['signal_quality'],
                        'red_amplitude': pulse_results['red_amplitude'],
                        'ir_amplitude': pulse_results['ir_amplitude'],
                        'peaks_detected': pulse_results['peaks_detected'],
                        'die_temperature_c': round(self.pulse_sensor.read_temperature(), 2),
                        'status': 'Good' if pulse_results['heart_rate'] and 60 <= pulse_results['heart_rate'] <= 100 else 'Check',
                        'timestamp': timestamp
                    }
                else:
                    # Provide diagnostic info to help debug why no pulse results yet
                    recent_red = []
                    recent_ir = []
                    try:
                        buf_len = len(self.signal_processor.red_buffer)
                        idx = self.signal_processor.buffer_index
                        for i in range(5):
                            j = (idx - 1 - i) % buf_len
                            recent_red.append(self.signal_processor.red_buffer[j])
                            recent_ir.append(self.signal_processor.ir_buffer[j])
                        recent_red.reverse(); recent_ir.reverse()
                    except Exception:
                        recent_red = []
                        recent_ir = []

                    self.sensor_data['pulse'] = {
                        'status': 'Collecting data...',
                        'signal_quality': 'Initializing',
                        'timestamp': timestamp,
                        'diagnostic': {
                            'buffer_index': getattr(self.signal_processor, 'buffer_index', None),
                            'buffer_size': getattr(self.signal_processor, 'buffer_size', None),
                            'recent_red_samples': [int(x) for x in recent_red],
                            'recent_ir_samples': [int(x) for x in recent_ir]
                        }
                    }

            except Exception as e:
                self.sensor_data['pulse'] = {'error': str(e), 'timestamp': timestamp}
        else:
            self.sensor_data['pulse'] = {'status': 'Sensor not initialized', 'timestamp': timestamp}

    def run_diagnostics(self, duration_s=5):
        """Run a short diagnostic: poll MAX30102 quickly and report counts + MLX raw reads"""
        print("\n=== Running hardware diagnostics ===")
        # I2C scan
        try:
            devices = self.i2c.scan()
            print(f"I2C devices: {[hex(d) for d in devices]}")
        except Exception as e:
            print(f"I2C scan error: {e}")

        # MLX raw reads
        try:
            raw_ta = self.temp_sensor._read_temp_raw(self.temp_sensor.MLX90614_TA)
            raw_to = self.temp_sensor._read_temp_raw(self.temp_sensor.MLX90614_TOBJ1)
            print(f"MLX raw ambient: {raw_ta}, raw object: {raw_to}")
        except Exception as e:
            print(f"MLX read error: {e}")

        # MAX30102 sampling test
        if not self.pulse_sensor:
            print("MAX30102 driver not instantiated")
            return

        print(f"Polling MAX30102 for {duration_s}s...")
        start = time.time()
        total_samples = 0
        last_time = time.time()
        try:
            while time.time() - start < duration_s:
                try:
                    self.pulse_sensor.check()
                except Exception:
                    pass
                while getattr(self.pulse_sensor, 'available', lambda: False)():
                    try:
                        r = self.pulse_sensor.pop_red_from_storage()
                        ir = self.pulse_sensor.pop_ir_from_storage()
                        total_samples += 1
                        # briefly print a sample for inspection
                        if total_samples <= 5:
                            print(f"Sample {total_samples}: RED={r}, IR={ir}")
                    except Exception:
                        break
                # small sleep to avoid hogging CPU
                time.sleep(0.01)

            elapsed = time.time() - start
            freq = total_samples / elapsed if elapsed > 0 else 0
            print(f"MAX30102 collected {total_samples} samples in {elapsed:.2f}s (~{freq:.1f} Hz)")
        except Exception as e:
            print(f"MAX30102 diagnostic error: {e}")
        # end diagnostics

    def _generate_alerts(self):
        """Generate health alerts based on sensor data"""
        alerts = []

        # Temperature alerts
        temp_data = self.sensor_data.get('temperature', {})
        if temp_data.get('object_c'):
            if temp_data['object_c'] > 38:
                alerts.append({
                    'type': 'warning',
                    'sensor': 'temperature',
                    'message': f'High temperature detected: {temp_data["object_c"]}°C',
                    'timestamp': time.time()
                })

        # Pulse alerts
        pulse_data = self.sensor_data.get('pulse', {})
        if pulse_data.get('heart_rate_bpm'):
            hr = pulse_data['heart_rate_bpm']
            if hr < 60 or hr > 100:
                alerts.append({
                    'type': 'critical' if hr < 50 or hr > 120 else 'warning',
                    'sensor': 'pulse',
                    'message': f'Heart rate abnormal: {hr} BPM',
                    'timestamp': time.time()
                })

        if pulse_data.get('spo2_percent'):
            spo2 = pulse_data['spo2_percent']
            if spo2 < 95:
                alerts.append({
                    'type': 'critical' if spo2 < 90 else 'warning',
                    'sensor': 'pulse',
                    'message': f'Low oxygen saturation: {spo2}%',
                    'timestamp': time.time()
                })

        self.sensor_data['alerts'] = alerts

    def start_monitoring(self):
        """Start continuous monitoring with dashboard updates"""
        print("🚀 Starting continuous health monitoring...")
        print("📊 Real-time dashboard available via WebSocket")
        print("🛑 Press Ctrl+C to stop monitoring")

        self.is_monitoring = True

        try:
            while self.is_monitoring:
                # Handle WebSocket connections
                self.websocket_server.handle_connections()

                # Collect sensor data
                self.reading_count += 1
                sensor_data = self._collect_sensor_data()

                # Broadcast to dashboard
                self.websocket_server.broadcast_data(sensor_data)

                # Console output every 10 readings
                if self.reading_count % 10 == 0:
                    self._print_status()

                # Memory cleanup
                if self.reading_count % 100 == 0:
                    gc.collect()

                time.sleep(2)  # 2-second intervals

        except KeyboardInterrupt:
            print("\n🛑 Monitoring stopped by user")
            self.is_monitoring = False
        except Exception as e:
            print(f"\n❌ Monitoring error: {e}")
            self.is_monitoring = False

    def _print_status(self):
        """Print current status to console"""
        uptime = int(time.time() - self.start_time)
        temp = self.sensor_data.get('temperature', {})
        pulse = self.sensor_data.get('pulse', {})
        location = self.sensor_data.get('location', {})

        print(f"\n📊 Status Update - Reading #{self.reading_count} | Uptime: {uptime//60}m {uptime%60}s")
        print(f"🌡️  Temperature: {temp.get('ambient_c', 'N/A')}°C ambient, {temp.get('object_c', 'N/A')}°C object")
        print(f"💓 Pulse: {pulse.get('heart_rate_bpm', 'N/A')} BPM, SpO2: {pulse.get('spo2_percent', 'N/A')}%")
        print(f"🛰️  GPS: {location.get('fix_quality', 'No Fix')}, Satellites: {location.get('satellites_used', 0)}")

        if self.sensor_data.get('alerts'):
            print(f"⚠️  Alerts: {len(self.sensor_data['alerts'])} active")

    def get_api_data(self):
        """Get current sensor data for API requests"""
        return self.sensor_data

# Usage Example and Configuration
def main():
    """Main function to start the health monitoring backend"""

    # Configuration - Update with your WiFi credentials
    WIFI_SSID = "Himkesh"
    WIFI_PASSWORD = "q557qmue"

    print("🏥 Starting Advanced Health Monitoring Backend...")

    # Initialize backend system
    backend = HealthMonitoringBackend(
        wifi_ssid=WIFI_SSID,
        wifi_password=WIFI_PASSWORD
    )

    # Start continuous monitoring
    backend.start_monitoring()

if __name__ == "__main__":
    main()
