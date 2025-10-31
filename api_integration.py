
# Web API Integration Layer for Frontend Dashboard
# RESTful API endpoints for health monitoring data
# Compatible with any frontend framework (React, Vue, Angular, vanilla JS)

import json
import time
from advanced_health_backend import HealthMonitoringBackend

class HealthMonitoringAPI:
    """RESTful API wrapper for the health monitoring backend"""

    def __init__(self, backend):
        self.backend = backend
        self.api_version = "v1.0"

    def handle_request(self, path, method="GET", params=None):
        """Handle HTTP requests and return appropriate responses"""

        # Add CORS headers for frontend compatibility
        headers = {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type",
            "Cache-Control": "no-cache"
        }

        try:
            if path == "/api/health/current":
                return self._get_current_data(), 200, headers
            elif path == "/api/health/temperature":
                return self._get_temperature_data(), 200, headers
            elif path == "/api/health/pulse":
                return self._get_pulse_data(), 200, headers
            elif path == "/api/health/location":
                return self._get_location_data(), 200, headers
            elif path == "/api/health/alerts":
                return self._get_alerts(), 200, headers
            elif path == "/api/health/status":
                return self._get_system_status(), 200, headers
            elif path == "/api/health/history":
                return self._get_historical_data(params), 200, headers
            else:
                return {"error": "Endpoint not found"}, 404, headers

        except Exception as e:
            return {"error": str(e)}, 500, headers

    def _get_current_data(self):
        """Get all current sensor data"""
        data = self.backend.get_api_data()

        # Format for frontend dashboard
        formatted_data = {
            "timestamp": data.get("timestamp", time.time()),
            "status": "active" if self.backend.is_monitoring else "inactive",
            "sensors": {
                "temperature": {
                    "ambient": data.get("temperature", {}).get("ambient_c"),
                    "object": data.get("temperature", {}).get("object_c"),
                    "difference": data.get("temperature", {}).get("difference_c"),
                    "status": data.get("temperature", {}).get("status", "Unknown"),
                    "unit": "°C"
                },
                "pulse": {
                    "heartRate": data.get("pulse", {}).get("heart_rate_bpm"),
                    "spo2": data.get("pulse", {}).get("spo2_percent"),
                    "signalQuality": data.get("pulse", {}).get("signal_quality", "Unknown"),
                    "dieTemperature": data.get("pulse", {}).get("die_temperature_c"),
                    "status": data.get("pulse", {}).get("status", "Unknown")
                },
                "location": {
                    "latitude": data.get("location", {}).get("latitude"),
                    "longitude": data.get("location", {}).get("longitude"),
                    "altitude": data.get("location", {}).get("altitude"),
                    "accuracy": data.get("location", {}).get("accuracy_m"),
                    "satellitesUsed": data.get("location", {}).get("satellites_used", 0),
                    "satellitesVisible": data.get("location", {}).get("satellites_visible", 0),
                    "fixQuality": data.get("location", {}).get("fix_quality", "No Fix"),
                    "speed": data.get("location", {}).get("speed_kmh", 0)
                }
            },
            "alerts": data.get("alerts", []),
            "system": {
                "uptime": data.get("system", {}).get("uptime_seconds", 0),
                "readingCount": data.get("system", {}).get("reading_count", 0),
                "memoryFree": data.get("system", {}).get("memory_free", 0),
                "version": self.api_version
            }
        }

        return formatted_data

    def _get_temperature_data(self):
        """Get temperature sensor data only"""
        data = self.backend.get_api_data()
        temp_data = data.get("temperature", {})

        return {
            "sensor": "MLX90614",
            "readings": {
                "ambient": {
                    "value": temp_data.get("ambient_c"),
                    "unit": "°C",
                    "status": "normal" if temp_data.get("ambient_c") and 20 <= temp_data.get("ambient_c") <= 35 else "abnormal"
                },
                "object": {
                    "value": temp_data.get("object_c"),
                    "unit": "°C",
                    "status": "normal" if temp_data.get("object_c") and temp_data.get("object_c") < 37.5 else "elevated"
                },
                "difference": {
                    "value": temp_data.get("difference_c"),
                    "unit": "°C"
                }
            },
            "timestamp": temp_data.get("timestamp", time.time()),
            "status": temp_data.get("status", "Unknown")
        }

    def _get_pulse_data(self):
        """Get pulse oximeter data only"""
        data = self.backend.get_api_data()
        pulse_data = data.get("pulse", {})

        heart_rate = pulse_data.get("heart_rate_bpm")
        spo2 = pulse_data.get("spo2_percent")

        return {
            "sensor": "MAX30102",
            "readings": {
                "heartRate": {
                    "value": heart_rate,
                    "unit": "BPM",
                    "status": self._classify_heart_rate(heart_rate),
                    "range": "60-100 normal"
                },
                "spo2": {
                    "value": spo2,
                    "unit": "%",
                    "status": self._classify_spo2(spo2),
                    "range": "95-100 normal"
                },
                "signalQuality": pulse_data.get("signal_quality", "Unknown"),
                "dieTemperature": {
                    "value": pulse_data.get("die_temperature_c"),
                    "unit": "°C"
                }
            },
            "signalStrength": {
                "red": pulse_data.get("red_amplitude", 0),
                "infrared": pulse_data.get("ir_amplitude", 0),
                "peaksDetected": pulse_data.get("peaks_detected", 0)
            },
            "timestamp": pulse_data.get("timestamp", time.time()),
            "status": pulse_data.get("status", "Unknown")
        }

    def _classify_heart_rate(self, hr):
        """Classify heart rate status"""
        if hr is None:
            return "unknown"
        elif hr < 50:
            return "bradycardia"
        elif hr > 100:
            return "tachycardia"
        else:
            return "normal"

    def _classify_spo2(self, spo2):
        """Classify SpO2 status"""
        if spo2 is None:
            return "unknown"
        elif spo2 < 90:
            return "critical"
        elif spo2 < 95:
            return "low"
        else:
            return "normal"

    def _get_location_data(self):
        """Get GPS location data only"""
        data = self.backend.get_api_data()
        location_data = data.get("location", {})

        return {
            "sensor": "NEO-6M",
            "position": {
                "latitude": location_data.get("latitude"),
                "longitude": location_data.get("longitude"),
                "altitude": {
                    "value": location_data.get("altitude"),
                    "unit": "meters"
                }
            },
            "accuracy": {
                "hdop": location_data.get("hdop"),
                "estimatedError": location_data.get("accuracy_m"),
                "unit": "meters"
            },
            "satellites": {
                "used": location_data.get("satellites_used", 0),
                "visible": location_data.get("satellites_visible", 0)
            },
            "movement": {
                "speed": {
                    "value": location_data.get("speed_kmh", 0),
                    "unit": "km/h"
                }
            },
            "time": {
                "utc": location_data.get("time_utc"),
                "date": location_data.get("date")
            },
            "fixQuality": location_data.get("fix_quality", "No Fix"),
            "history": location_data.get("location_history", []),
            "timestamp": location_data.get("timestamp", time.time())
        }

    def _get_alerts(self):
        """Get current health alerts"""
        data = self.backend.get_api_data()
        alerts = data.get("alerts", [])

        # Categorize alerts
        critical_alerts = [a for a in alerts if a.get("type") == "critical"]
        warning_alerts = [a for a in alerts if a.get("type") == "warning"]

        return {
            "total": len(alerts),
            "critical": len(critical_alerts),
            "warnings": len(warning_alerts),
            "alerts": alerts,
            "lastUpdated": time.time()
        }

    def _get_system_status(self):
        """Get system status and diagnostics"""
        data = self.backend.get_api_data()
        system_data = data.get("system", {})

        uptime_seconds = system_data.get("uptime_seconds", 0)
        hours = uptime_seconds // 3600
        minutes = (uptime_seconds % 3600) // 60
        seconds = uptime_seconds % 60

        return {
            "status": "online" if self.backend.is_monitoring else "offline",
            "uptime": {
                "seconds": uptime_seconds,
                "formatted": f"{hours:02d}:{minutes:02d}:{seconds:02d}"
            },
            "performance": {
                "readingsPerformed": system_data.get("reading_count", 0),
                "memoryFree": system_data.get("memory_free", 0),
                "averageReadingTime": "2 seconds"
            },
            "sensors": {
                "temperature": "MLX90614" if self.backend.temp_sensor else "Not Connected",
                "pulse": "MAX30102" if self.backend.pulse_initialized else "Not Connected", 
                "gps": "NEO-6M" if self.backend.gps_tracker else "Not Connected"
            },
            "network": {
                "websocketClients": len(self.backend.websocket_server.clients),
                "apiVersion": self.api_version
            },
            "timestamp": time.time()
        }

    def _get_historical_data(self, params):
        """Get historical data (placeholder for future implementation)"""
        # This would connect to a database in a full implementation
        return {
            "message": "Historical data feature coming soon",
            "availableEndpoints": [
                "/api/health/current",
                "/api/health/temperature", 
                "/api/health/pulse",
                "/api/health/location",
                "/api/health/alerts",
                "/api/health/status"
            ]
        }

# HTTP Server for API endpoints
class SimpleHTTPServer:
    """Simple HTTP server for API requests"""

    def __init__(self, backend, port=8080):
        self.backend = backend
        self.api = HealthMonitoringAPI(backend)
        self.port = port

    def start(self):
        """Start the HTTP server"""
        import socket
        import select

        self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.socket.bind(('0.0.0.0', self.port))
        self.socket.listen(5)
        self.socket.setblocking(False)

        print(f"🌐 HTTP API Server started on port {self.port}")
        print("📋 Available endpoints:")
        print("   • GET /api/health/current    - All sensor data")
        print("   • GET /api/health/temperature - Temperature only")  
        print("   • GET /api/health/pulse      - Pulse oximeter only")
        print("   • GET /api/health/location   - GPS location only")
        print("   • GET /api/health/alerts     - Health alerts")
        print("   • GET /api/health/status     - System status")

    def handle_requests(self):
        """Handle incoming HTTP requests"""
        try:
            ready = select.select([self.socket], [], [], 0)
            if ready[0]:
                client, addr = self.socket.accept()

                try:
                    request = client.recv(1024).decode()
                    if request:
                        response = self._process_request(request)
                        client.send(response.encode())
                finally:
                    client.close()

        except Exception as e:
            pass  # Ignore connection errors

    def _process_request(self, request_data):
        """Process HTTP request and generate response"""
        lines = request_data.split('\r\n')
        if not lines:
            return self._create_response({"error": "Invalid request"}, 400)

        request_line = lines[0]
        parts = request_line.split(' ')

        if len(parts) < 2:
            return self._create_response({"error": "Invalid request format"}, 400)

        method = parts[0]
        path = parts[1]

        # Handle CORS preflight requests
        if method == "OPTIONS":
            return self._create_cors_response()

        # Process API request
        data, status_code, headers = self.api.handle_request(path, method)
        return self._create_response(data, status_code, headers)

    def _create_response(self, data, status_code=200, headers=None):
        """Create HTTP response"""
        if headers is None:
            headers = {"Content-Type": "application/json"}

        status_text = {
            200: "OK",
            400: "Bad Request", 
            404: "Not Found",
            500: "Internal Server Error"
        }.get(status_code, "Unknown")

        json_data = json.dumps(data)

        response = f"HTTP/1.1 {status_code} {status_text}\r\n"
        for key, value in headers.items():
            response += f"{key}: {value}\r\n"
        response += f"Content-Length: {len(json_data)}\r\n"
        response += "\r\n"
        response += json_data

        return response

    def _create_cors_response(self):
        """Create CORS preflight response"""
        return ("HTTP/1.1 200 OK\r\n"
                "Access-Control-Allow-Origin: *\r\n"
                "Access-Control-Allow-Methods: GET, POST, OPTIONS\r\n"
                "Access-Control-Allow-Headers: Content-Type\r\n"
                "Content-Length: 0\r\n"
                "\r\n")

# Enhanced main function with API server
def main_with_api():
    """Main function with both WebSocket and HTTP API servers"""

    # Configuration
    WIFI_SSID = "Your_WiFi_Name"
    WIFI_PASSWORD = "Your_WiFi_Password"

    print("🏥 Starting Advanced Health Monitoring with API...")

    # Initialize backend
    backend = HealthMonitoringBackend(
        wifi_ssid=WIFI_SSID,
        wifi_password=WIFI_PASSWORD
    )

    # Start HTTP API server
    api_server = SimpleHTTPServer(backend, port=8080)
    api_server.start()

    print("✅ All servers running!")
    print("📊 WebSocket Dashboard: ws://10.196.89.150")
    print("🔗 REST API: http://10.196.89.150/api/health/*")

    # Start monitoring with API handling
    try:
        while backend.is_monitoring:
            # Handle WebSocket connections
            backend.websocket_server.handle_connections()

            # Handle HTTP API requests  
            api_server.handle_requests()

            # Collect and broadcast sensor data
            backend.reading_count += 1
            sensor_data = backend._collect_sensor_data()
            backend.websocket_server.broadcast_data(sensor_data)

            # Status updates
            if backend.reading_count % 10 == 0:
                backend._print_status()

            if backend.reading_count % 100 == 0:
                import gc
                gc.collect()

            time.sleep(2)

    except KeyboardInterrupt:
        print("\n🛑 Shutting down all servers...")
        backend.is_monitoring = False

if __name__ == "__main__":
    main_with_api()
