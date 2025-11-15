# 🏥 Complete Health Monitoring System - Installation & Usage Guide (v2.0)

This guide provides comprehensive instructions for setting up your advanced health monitoring system with a Raspberry Pi Pico W, integrated sensors, and a real-time Supabase-connected dashboard.

## 📋 System Overview

This system integrates:
- **MAX30102** Pulse Oximeter with advanced signal filtering.
- **MLX90614** IR Temperature Sensor.
- **NEO-6M** GPS Module.
- **Raspberry Pi Pico W** as the backend server.
- **Real-time Dashboard** that connects to the Pico via WebSocket.
- **Supabase Integration** for data logging and historical charting.

## 🔧 Hardware Setup

Connect your sensors to the Raspberry Pi Pico W as follows. Ensure all components share a common ground (GND).