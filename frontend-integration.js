
// Frontend Integration Code for Health Monitoring Dashboard
// Compatible with the HTML dashboard - adds real-time data updates
// Connects to both WebSocket and REST API backends

class HealthMonitoringClient {
    constructor(config = {}) {
        this.config = {
            websocketUrl: config.websocketUrl || 'ws://192.168.1.100:80',
            apiUrl: config.apiUrl || 'http://192.168.1.100:8080',
            updateInterval: config.updateInterval || 2000,
            retryAttempts: config.retryAttempts || 5,
            ...config
        };

        this.websocket = null;
        this.isConnected = false;
        this.retryCount = 0;
        this.lastData = null;
        this.updateCallbacks = [];
        this.alertCallbacks = [];

        this.init();
    }

    init() {
        console.log('🏥 Initializing Health Monitoring Client...');
        this.connectWebSocket();
        this.startDataPolling();
    }

    // WebSocket connection for real-time data
    connectWebSocket() {
        if (this.websocket) {
            this.websocket.close();
        }

        try {
            console.log(`🔌 Connecting to WebSocket: ${this.config.websocketUrl}`);
            this.websocket = new WebSocket(this.config.websocketUrl);

            this.websocket.onopen = () => {
                console.log('✅ WebSocket connected');
                this.isConnected = true;
                this.retryCount = 0;
                this.updateStatus('connected');
            };

            this.websocket.onmessage = (event) => {
                try {
                    const data = JSON.parse(event.data);
                    this.handleDataUpdate(data);
                } catch (error) {
                    console.error('❌ Error parsing WebSocket data:', error);
                }
            };

            this.websocket.onclose = () => {
                console.log('🔌 WebSocket disconnected');
                this.isConnected = false;
                this.updateStatus('disconnected');
                this.attemptReconnect();
            };

            this.websocket.onerror = (error) => {
                console.error('❌ WebSocket error:', error);
                this.updateStatus('error');
            };

        } catch (error) {
            console.error('❌ WebSocket connection failed:', error);
            this.attemptReconnect();
        }
    }

    attemptReconnect() {
        if (this.retryCount < this.config.retryAttempts) {
            this.retryCount++;
            const delay = Math.min(1000 * Math.pow(2, this.retryCount), 30000);
            console.log(`🔄 Attempting reconnect ${this.retryCount}/${this.config.retryAttempts} in ${delay/1000}s`);

            setTimeout(() => {
                this.connectWebSocket();
            }, delay);
        } else {
            console.error('❌ Max reconnection attempts reached. Using REST API fallback.');
            this.updateStatus('fallback');
        }
    }

    // REST API polling as fallback
    startDataPolling() {
        setInterval(async () => {
            if (!this.isConnected) {
                try {
                    const data = await this.fetchCurrentData();
                    this.handleDataUpdate(data);
                } catch (error) {
                    console.error('❌ API polling failed:', error);
                }
            }
        }, this.config.updateInterval);
    }

    // REST API methods
    async fetchCurrentData() {
        const response = await fetch(`${this.config.apiUrl}/api/health/current`);
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        return await response.json();
    }

    async fetchTemperatureData() {
        const response = await fetch(`${this.config.apiUrl}/api/health/temperature`);
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        return await response.json();
    }

    async fetchPulseData() {
        const response = await fetch(`${this.config.apiUrl}/api/health/pulse`);
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        return await response.json();
    }

    async fetchLocationData() {
        const response = await fetch(`${this.config.apiUrl}/api/health/location`);
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        return await response.json();
    }

    async fetchAlerts() {
        const response = await fetch(`${this.config.apiUrl}/api/health/alerts`);
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        return await response.json();
    }

    async fetchSystemStatus() {
        const response = await fetch(`${this.config.apiUrl}/api/health/status`);
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        return await response.json();
    }

    // Data handling and callbacks
    handleDataUpdate(data) {
        this.lastData = data;

        // Update dashboard elements
        this.updateDashboard(data);

        // Trigger callbacks
        this.updateCallbacks.forEach(callback => {
            try {
                callback(data);
            } catch (error) {
                console.error('❌ Update callback error:', error);
            }
        });

        // Handle alerts
        if (data.alerts && data.alerts.length > 0) {
            this.handleAlerts(data.alerts);
        }
    }

    updateDashboard(data) {
        // Update temperature data
        if (data.sensors && data.sensors.temperature) {
            this.updateTemperatureDisplay(data.sensors.temperature);
        }

        // Update pulse data
        if (data.sensors && data.sensors.pulse) {
            this.updatePulseDisplay(data.sensors.pulse);
        }

        // Update location data
        if (data.sensors && data.sensors.location) {
            this.updateLocationDisplay(data.sensors.location);
        }

        // Update system status
        if (data.system) {
            this.updateSystemDisplay(data.system);
        }

        // Update timestamp
        this.updateTimestamp(data.timestamp);
    }

    updateTemperatureDisplay(tempData) {
        // Update ambient temperature
        const ambientEl = document.getElementById('ambient-temp');
        if (ambientEl && tempData.ambient !== null) {
            ambientEl.textContent = `${tempData.ambient}°C`;
            ambientEl.className = this.getTemperatureClass(tempData.ambient, 'ambient');
        }

        // Update object temperature  
        const objectEl = document.getElementById('object-temp');
        if (objectEl && tempData.object !== null) {
            objectEl.textContent = `${tempData.object}°C`;
            objectEl.className = this.getTemperatureClass(tempData.object, 'object');
        }

        // Update status
        const statusEl = document.getElementById('temp-status');
        if (statusEl) {
            statusEl.textContent = tempData.status || 'Unknown';
            statusEl.className = `status ${tempData.status.toLowerCase()}`;
        }
    }

    updatePulseDisplay(pulseData) {
        // Update heart rate
        const hrEl = document.getElementById('heart-rate');
        if (hrEl && pulseData.heartRate) {
            hrEl.textContent = `${pulseData.heartRate} BPM`;
            hrEl.className = this.getHeartRateClass(pulseData.heartRate);
        }

        // Update SpO2
        const spo2El = document.getElementById('spo2');
        if (spo2El && pulseData.spo2) {
            spo2El.textContent = `${pulseData.spo2}%`;
            spo2El.className = this.getSpO2Class(pulseData.spo2);
        }

        // Update signal quality
        const signalEl = document.getElementById('signal-quality');
        if (signalEl) {
            signalEl.textContent = pulseData.signalQuality || 'Unknown';
            signalEl.className = `signal ${this.getSignalQualityClass(pulseData.signalQuality)}`;
        }
    }

    updateLocationDisplay(locationData) {
        // Update coordinates
        const coordsEl = document.getElementById('coordinates');
        if (coordsEl && locationData.latitude && locationData.longitude) {
            coordsEl.textContent = `${locationData.latitude.toFixed(6)}, ${locationData.longitude.toFixed(6)}`;
        }

        // Update satellites
        const satsEl = document.getElementById('satellites');
        if (satsEl) {
            satsEl.textContent = `${locationData.satellitesUsed}/${locationData.satellitesVisible}`;
        }

        // Update GPS status
        const gpsStatusEl = document.getElementById('gps-status');
        if (gpsStatusEl) {
            gpsStatusEl.textContent = locationData.fixQuality || 'No Fix';
            gpsStatusEl.className = `gps-status ${locationData.fixQuality === 'GPS Fix' ? 'active' : 'inactive'}`;
        }

        // Update map if available
        this.updateMap(locationData);
    }

    updateSystemDisplay(systemData) {
        // Update uptime
        const uptimeEl = document.getElementById('uptime');
        if (uptimeEl && systemData.uptime) {
            const hours = Math.floor(systemData.uptime / 3600);
            const minutes = Math.floor((systemData.uptime % 3600) / 60);
            uptimeEl.textContent = `${hours}h ${minutes}m`;
        }

        // Update reading count
        const countEl = document.getElementById('reading-count');
        if (countEl) {
            countEl.textContent = systemData.readingCount || 0;
        }

        // Update memory
        const memEl = document.getElementById('memory-free');
        if (memEl && systemData.memoryFree) {
            memEl.textContent = `${(systemData.memoryFree / 1024).toFixed(1)} KB`;
        }
    }

    updateTimestamp(timestamp) {
        const timestampEl = document.getElementById('last-update');
        if (timestampEl) {
            const date = new Date(timestamp * 1000);
            timestampEl.textContent = date.toLocaleTimeString();
        }
    }

    updateMap(locationData) {
        // Update Google Maps embed if coordinates available
        if (locationData.latitude && locationData.longitude) {
            const mapEl = document.getElementById('map-frame');
            if (mapEl) {
                const lat = locationData.latitude;
                const lng = locationData.longitude;
                const mapUrl = `https://maps.google.com/maps?q=${lat},${lng}&t=m&z=15&output=embed&iwloc=addr&hl=en`;
                mapEl.src = mapUrl;
            }
        }
    }

    handleAlerts(alerts) {
        // Clear existing alerts
        const alertContainer = document.getElementById('alert-container');
        if (alertContainer) {
            alertContainer.innerHTML = '';
        }

        // Display new alerts
        alerts.forEach(alert => {
            this.displayAlert(alert);
        });

        // Trigger alert callbacks
        this.alertCallbacks.forEach(callback => {
            try {
                callback(alerts);
            } catch (error) {
                console.error('❌ Alert callback error:', error);
            }
        });
    }

    displayAlert(alert) {
        const alertContainer = document.getElementById('alert-container');
        if (!alertContainer) return;

        const alertEl = document.createElement('div');
        alertEl.className = `alert alert-${alert.type}`;
        alertEl.innerHTML = `
            <div class="alert-header">
                <span class="alert-icon">${alert.type === 'critical' ? '🚨' : '⚠️'}</span>
                <span class="alert-sensor">${alert.sensor.toUpperCase()}</span>
            </div>
            <div class="alert-message">${alert.message}</div>
            <div class="alert-time">${new Date(alert.timestamp * 1000).toLocaleTimeString()}</div>
        `;

        alertContainer.appendChild(alertEl);

        // Auto-remove after 30 seconds for warnings, keep critical alerts
        if (alert.type === 'warning') {
            setTimeout(() => {
                if (alertEl.parentNode) {
                    alertEl.parentNode.removeChild(alertEl);
                }
            }, 30000);
        }
    }

    updateStatus(status) {
        const statusEl = document.getElementById('connection-status');
        if (statusEl) {
            const statusMap = {
                'connected': { text: 'Connected', class: 'connected', icon: '🟢' },
                'disconnected': { text: 'Disconnected', class: 'disconnected', icon: '🔴' },
                'error': { text: 'Error', class: 'error', icon: '❌' },
                'fallback': { text: 'API Mode', class: 'fallback', icon: '🟡' }
            };

            const statusInfo = statusMap[status] || statusMap['error'];
            statusEl.innerHTML = `${statusInfo.icon} ${statusInfo.text}`;
            statusEl.className = `connection-status ${statusInfo.class}`;
        }
    }

    // Classification helpers
    getTemperatureClass(temp, type) {
        if (temp === null) return 'temp unknown';

        if (type === 'ambient') {
            if (temp < 15) return 'temp cold';
            if (temp > 30) return 'temp hot';
            return 'temp normal';
        } else { // object
            if (temp < 35) return 'temp normal';
            if (temp > 38) return 'temp fever';
            if (temp > 37) return 'temp elevated';
            return 'temp normal';
        }
    }

    getHeartRateClass(hr) {
        if (!hr) return 'hr unknown';
        if (hr < 50) return 'hr low';
        if (hr > 100) return 'hr high';
        return 'hr normal';
    }

    getSpO2Class(spo2) {
        if (!spo2) return 'spo2 unknown';
        if (spo2 < 90) return 'spo2 critical';
        if (spo2 < 95) return 'spo2 low';
        return 'spo2 normal';
    }

    getSignalQualityClass(quality) {
        if (!quality) return 'unknown';
        const q = quality.toLowerCase();
        if (q.includes('excellent')) return 'excellent';
        if (q.includes('good')) return 'good';
        if (q.includes('fair')) return 'fair';
        return 'poor';
    }

    // Public API for callbacks
    onUpdate(callback) {
        this.updateCallbacks.push(callback);
    }

    onAlert(callback) {
        this.alertCallbacks.push(callback);
    }

    // Manual refresh
    async refresh() {
        try {
            const data = await this.fetchCurrentData();
            this.handleDataUpdate(data);
        } catch (error) {
            console.error('❌ Manual refresh failed:', error);
        }
    }

    // Disconnect
    disconnect() {
        if (this.websocket) {
            this.websocket.close();
        }
        this.isConnected = false;
    }
}

// CSS styles for the dashboard
const dashboardStyles = `
<style>
.alert {
    margin: 10px 0;
    padding: 15px;
    border-radius: 8px;
    border-left: 4px solid;
    animation: slideIn 0.3s ease-out;
}

.alert-critical {
    background-color: #fee;
    border-color: #dc3545;
    color: #721c24;
}

.alert-warning {
    background-color: #fff3cd;
    border-color: #ffc107;
    color: #856404;
}

.alert-header {
    display: flex;
    align-items: center;
    gap: 8px;
    font-weight: bold;
    margin-bottom: 5px;
}

.alert-message {
    font-size: 14px;
    margin-bottom: 5px;
}

.alert-time {
    font-size: 12px;
    opacity: 0.7;
}

.connection-status {
    padding: 5px 10px;
    border-radius: 4px;
    font-size: 12px;
    font-weight: bold;
}

.connection-status.connected {
    background-color: #d4edda;
    color: #155724;
}

.connection-status.disconnected {
    background-color: #f8d7da;
    color: #721c24;
}

.connection-status.error {
    background-color: #f8d7da;
    color: #721c24;
}

.connection-status.fallback {
    background-color: #fff3cd;
    color: #856404;
}

.temp.normal { color: #28a745; }
.temp.elevated { color: #ffc107; }
.temp.fever, .temp.hot { color: #dc3545; }
.temp.cold { color: #17a2b8; }
.temp.unknown { color: #6c757d; }

.hr.normal { color: #28a745; }
.hr.low, .hr.high { color: #dc3545; }
.hr.unknown { color: #6c757d; }

.spo2.normal { color: #28a745; }
.spo2.low { color: #ffc107; }
.spo2.critical { color: #dc3545; }
.spo2.unknown { color: #6c757d; }

.signal.excellent { color: #28a745; }
.signal.good { color: #28a745; }
.signal.fair { color: #ffc107; }
.signal.poor { color: #dc3545; }
.signal.unknown { color: #6c757d; }

.gps-status.active { color: #28a745; }
.gps-status.inactive { color: #dc3545; }

@keyframes slideIn {
    from { opacity: 0; transform: translateY(-10px); }
    to { opacity: 1; transform: translateY(0); }
}
</style>
`;

// Initialize the health monitoring client
function initializeHealthMonitoring() {
    // Add styles to the document
    document.head.insertAdjacentHTML('beforeend', dashboardStyles);

    // Create monitoring client with your Pico W IP address
    const client = new HealthMonitoringClient({
        websocketUrl: 'ws://10.196.89.150',    // Update with your Pico W IP
        apiUrl: 'http://10.196.89.150',      // Update with your Pico W IP
        updateInterval: 2000,
        retryAttempts: 5
    });

    // Add custom callbacks
    client.onUpdate((data) => {
        console.log('📊 Data updated:', data);
        // Add your custom data handling here
    });

    client.onAlert((alerts) => {
        console.log('🚨 Alerts:', alerts);
        // Add your custom alert handling here

        // Example: Browser notification for critical alerts
        if (Notification.permission === 'granted') {
            alerts.forEach(alert => {
                if (alert.type === 'critical') {
                    new Notification('Health Alert', {
                        body: alert.message,
                        icon: '🏥'
                    });
                }
            });
        }
    });

    // Add manual refresh button functionality
    const refreshBtn = document.getElementById('refresh-btn');
    if (refreshBtn) {
        refreshBtn.onclick = () => client.refresh();
    }

    // Request notification permission
    if (Notification.permission === 'default') {
        Notification.requestPermission();
    }

    console.log('✅ Health monitoring client initialized');
    return client;
}

// Auto-initialize when DOM is ready
if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initializeHealthMonitoring);
} else {
    initializeHealthMonitoring();
}
