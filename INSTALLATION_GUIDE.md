
# 🏥 Complete Health Monitoring System - Installation & Usage Guide

## 📋 System Overview

This advanced health monitoring system integrates:
- **MAX30102** Pulse Oximeter with advanced signal filtering
- **MLX90614** IR Temperature Sensor
- **NEO-6M** GPS Module
- **Real-time Dashboard** with WebSocket & REST API
- **Advanced Signal Processing** with multiple filter techniques

## 🔧 Hardware Setup

### Pin Connections:
```
Raspberry Pi Pico W Connections:
├── All I2C Devices (MAX30102 & MLX90614):
│   ├── SDA → GP0 (Pin 1)
│   ├── SCL → GP1 (Pin 2)  
│   ├── VCC → 3.3V (Pin 36)
│   └── GND → GND (Pin 38)
└── NEO-6M GPS:
    ├── RX → GP4 (Pin 6)
    ├── TX → GP5 (Pin 7)
    ├── VCC → 3.3V (Pin 36)
    └── GND → GND (Pin 38)
```

## 📦 Software Installation

### Step 1: Install MicroPython Libraries
```python
# Install required libraries using MIP
import mip

# Install MAX30102 library
mip.install("github:n-elia/MAX30102-MicroPython-driver")

# Install GPS library  
mip.install("micropython-gps")
```

### Step 2: Upload Backend Code
1. Copy `advanced_health_backend.py` to your Pico W
2. Copy `api_integration.py` to your Pico W
3. Update WiFi credentials in both files:
```python
WIFI_SSID = "Your_WiFi_Network_Name"
WIFI_PASSWORD = "Your_WiFi_Password"
```

### Step 3: Frontend Dashboard Integration
1. Add the `frontend-integration.js` to your HTML dashboard
2. Update the IP addresses in the JavaScript:
```javascript
const client = new HealthMonitoringClient({
    websocketUrl: 'ws://YOUR_PICO_W_IP:80',
    apiUrl: 'http://YOUR_PICO_W_IP:8080'
});
```

## 🚀 Running the System

### Method 1: Full Backend with API (Recommended)
```python
from api_integration import main_with_api
main_with_api()
```

### Method 2: WebSocket Only
```python  
from advanced_health_backend import HealthMonitoringBackend

backend = HealthMonitoringBackend(
    wifi_ssid="Your_WiFi_Name",
    wifi_password="Your_WiFi_Password"
)
backend.start_monitoring()
```

## 📡 API Endpoints

The system provides these REST API endpoints:

| Endpoint | Description | Response Format |
|----------|-------------|-----------------|
| `GET /api/health/current` | All sensor data | Complete health status |
| `GET /api/health/temperature` | Temperature only | MLX90614 readings |
| `GET /api/health/pulse` | Pulse oximeter only | MAX30102 with filtering |
| `GET /api/health/location` | GPS data only | NEO-6M location info |
| `GET /api/health/alerts` | Health alerts | Critical/warning alerts |
| `GET /api/health/status` | System status | Uptime, performance, etc |

## 🎯 Advanced Signal Processing Features

### 1. Butterworth Bandpass Filter
- **Frequency Range**: 0.75-3.5 Hz (45-210 BPM)
- **Order**: 3rd order for optimal response
- **Purpose**: Removes noise outside heart rate range

### 2. Moving Average Filter  
- **Window Size**: 8 samples
- **Purpose**: Smooths signal, reduces high-frequency noise
- **Effect**: Cleaner pulse waveform

### 3. DC Component Removal
- **Method**: Signal mean subtraction
- **Purpose**: Eliminates baseline drift
- **Benefit**: Better peak detection

### 4. Amplitude Normalization
- **Range**: 0-1 scaling
- **Purpose**: Consistent signal processing
- **Advantage**: Improved algorithm reliability

### 5. Enhanced Peak Detection
- **Threshold**: 2% above signal mean
- **Validation**: Peak shape and interval checking
- **Result**: Accurate heart rate calculation

## 📊 Dashboard Integration

### HTML Elements Required:
```html
<!-- Temperature Display -->
<span id="ambient-temp">--</span>
<span id="object-temp">--</span>
<span id="temp-status">--</span>

<!-- Pulse Display -->
<span id="heart-rate">--</span>
<span id="spo2">--</span>
<span id="signal-quality">--</span>

<!-- GPS Display -->
<span id="coordinates">--</span>
<span id="satellites">--</span>
<span id="gps-status">--</span>
<iframe id="map-frame"></iframe>

<!-- System Status -->
<span id="uptime">--</span>
<span id="reading-count">--</span>
<span id="memory-free">--</span>
<span id="last-update">--</span>

<!-- Alerts -->
<div id="alert-container"></div>

<!-- Connection Status -->
<span id="connection-status">--</span>
```

### JavaScript Integration:
```html
<script src="frontend-integration.js"></script>
<script>
// The system auto-initializes
// Customize callbacks as needed
</script>
```

## ⚡ Performance Optimization

### Memory Management:
- Automatic garbage collection every 100 readings
- Circular buffers for signal processing
- Efficient data structures

### Network Optimization:
- WebSocket for real-time updates
- REST API for reliable fallback
- Automatic reconnection logic

### Signal Processing Optimization:
- 400 Hz sampling rate
- Real-time filtering pipeline
- Optimized algorithms for MicroPython

## 🛠️ Troubleshooting

### Common Issues:

1. **Sensor Not Found**
   - Check I2C connections
   - Verify power supply (3.3V)
   - Run I2C scanner

2. **Poor Signal Quality**
   - Ensure finger covers entire sensor
   - Check for ambient light interference
   - Verify sensor positioning

3. **GPS No Fix**
   - Move to open area
   - Check antenna connection
   - Wait 1-3 minutes for cold start

4. **WiFi Connection Failed**
   - Verify credentials
   - Check signal strength
   - Restart Pico W

### Debug Commands:
```python
# Check I2C devices
i2c = SoftI2C(sda=Pin(0), scl=Pin(1), freq=400000)
print("I2C devices:", [hex(x) for x in i2c.scan()])

# Check MAX30102
from max30102 import MAX30102
sensor = MAX30102(i2c=i2c)
print("MAX30102 Part ID:", hex(sensor.get_part_id() or 0))

# Check GPS
from machine import UART
uart = UART(1, baudrate=9600, tx=Pin(5), rx=Pin(4))
print("GPS data:", uart.read())
```

## 📈 Health Monitoring Alerts

The system automatically generates alerts for:

### Critical Alerts:
- Heart rate < 50 or > 120 BPM
- SpO2 < 90%
- Temperature > 39°C

### Warning Alerts:
- Heart rate 50-60 or 100-120 BPM  
- SpO2 90-95%
- Temperature 37-39°C

## 🔒 Security Features

- CORS headers for safe web integration
- Input validation and error handling
- Automatic connection retry with backoff
- Memory leak prevention

## 📱 Browser Notifications

The system supports browser notifications for critical health alerts:
- Automatic permission request
- Critical alert notifications
- Customizable notification settings

## 🎨 Dashboard Styling

The frontend integration includes CSS classes for:
- Status indicators (normal, warning, critical)
- Connection status display
- Animated alerts
- Responsive design elements

## 🔄 Continuous Operation

The system is designed for 24/7 operation:
- Automatic error recovery
- Memory management
- Connection monitoring
- Performance optimization

## 📞 Support

For technical support:
1. Check hardware connections
2. Verify software installation
3. Review console output
4. Check API responses
5. Monitor system performance

This complete system provides professional-grade health monitoring with real-time dashboard integration and advanced signal processing capabilities.
