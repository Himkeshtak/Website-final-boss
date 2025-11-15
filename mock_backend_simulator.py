import asyncio
import websockets
import aiohttp # <-- New import
import json
import random
import time
from datetime import datetime
from http import HTTPStatus

# --- CONFIGURATION ---
HOST = 'localhost'
PORT = 8765
# --- IMPORTANT: PASTE YOUR GEMINI API KEY HERE ---
GEMINI_API_KEY = "YOUR_GEMINI_API_KEY" # <-- PASTE YOUR KEY HERE

# --- DATA SIMULATION (Unchanged) ---
def generate_sensor_data():
    """Generates a dictionary of realistic, slightly randomized sensor data."""
    base_body_temp = 38.5
    base_ambient_temp = 24.0
    base_heart_rate = 85
    base_spo2 = 98.0
    base_lat, base_lng = 19.0760, 72.8777 # Mumbai coordinates

    data = {
        'timestamp': time.time(),
        'temperature': {
            'ambient_c': round(base_ambient_temp + random.uniform(-1.5, 1.5), 2),
            'object_c': round(base_body_temp + random.uniform(-0.5, 0.5), 2)
        },
        'pulse': {
            'heart_rate': base_heart_rate + random.randint(-5, 5),
            'spo2': round(base_spo2 + random.uniform(-1.0, 0.5), 2),
            'signal_quality': "Good",
            'peaks_detected': random.randint(4, 6)
        },
        'location': {
            'valid': True,
            'latitude': round(base_lat + random.uniform(-0.0005, 0.0005), 6),
            'longitude': round(base_lng + random.uniform(-0.0005, 0.0005), 6),
            'satellites_used': random.randint(7, 12),
            'fix_quality': 'GPS Fix'
        }
    }
    
    if random.random() < 0.05: # 5% chance of a critical reading
        print("!! Simulating a critical SpO2 reading !!")
        data['pulse']['spo2'] = round(random.uniform(89.0, 91.5), 2)

    return data


# --- NEW: GEMINI API PROXY LOGIC ---
async def fetch_gemini_insights(breed):
    """Securely fetches insights from the Gemini API."""
    if not GEMINI_API_KEY or GEMINI_API_KEY == "YOUR_GEMINI_API_KEY":
        return {"error": "Gemini API key is not configured on the server."}

    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash-latest:generateContent?key={GEMINI_API_KEY}"
    
    prompt = f"You are a helpful assistant for dog handlers. Provide practical, actionable tips for a {breed}. Structure the response in HTML. Use <h4> with TailwindCSS classes 'font-bold text-sky-300 mt-4 mb-2' for headings: 'Diet & Nutrition', 'Exercise Needs', and 'Grooming & Health'. Under each heading, provide 3-4 bullet points in a <ul> list with class 'list-disc list-inside text-left text-gray-300 space-y-1'. Conclude with a short, friendly disclaimer to always consult a professional veterinarian."

    payload = {"contents": [{"parts": [{"text": prompt}]}]}
    headers = {'Content-Type': 'application/json'}

    async with aiohttp.ClientSession() as session:
        try:
            async with session.post(url, json=payload, headers=headers) as response:
                if response.status == 200:
                    result = await response.json()
                    # Extract the text content
                    return {"text": result['candidates'][0]['content']['parts'][0]['text']}
                else:
                    error_text = await response.text()
                    print(f"Gemini API Error {response.status}: {error_text}")
                    return {"error": f"Failed to get insights from Gemini API. Status: {response.status}"}
        except Exception as e:
            print(f"Error calling Gemini API: {e}")
            return {"error": f"An internal server error occurred: {e}"}


# --- WEBSOCKET & HTTP SERVER LOGIC ---
connected_clients = set()

async def process_request(path, request_headers):
    """
    Handles all incoming requests. Routes to WebSocket or HTTP handlers.
    """
    # Route WebSocket requests
    if "Upgrade" in request_headers.headers and request_headers.headers["Upgrade"].lower() == "websocket":
        return None  # Let the websockets library handle the handshake

    # Route AI Insights (HTTP POST) requests
    if path == "/api/get-insights" and request_headers.method == "POST":
        content_length = int(request_headers.headers.get('Content-Length', 0))
        post_data = await request_headers.body.read(content_length)
        body = json.loads(post_data)
        breed = body.get('breed', 'dog')
        
        print(f"🤖 Received AI insight request for breed: {breed}")
        insights = await fetch_gemini_insights(breed)
        
        response_body = json.dumps(insights).encode('utf-8')
        headers = [('Content-Type', 'application/json')]
        return (HTTPStatus.OK, headers, response_body)

    # Handle all other plain HTTP requests
    print(f"🔍 Received unhandled HTTP request for '{path}'. Responding with Not Found.")
    return (HTTPStatus.NOT_FOUND, [], b"Not Found\n")


async def handler(websocket):
    """Handles the WebSocket connection after a successful handshake."""
    print(f"✅ WebSocket client connected from {websocket.remote_address}")
    connected_clients.add(websocket)
    try:
        while True:
            sensor_data = generate_sensor_data()
            json_data = json.dumps(sensor_data)
            await asyncio.gather(*[client.send(json_data) for client in connected_clients])
            
            print(f"-> Sent data at {datetime.now().strftime('%H:%M:%S')}: HR={sensor_data['pulse']['heart_rate']} BPM, SpO2={sensor_data['pulse']['spo2']}%")
            await asyncio.sleep(2)
    except (websockets.exceptions.ConnectionClosed, websockets.exceptions.ConnectionClosedError):
        print(f"🔌 Client disconnected from {websocket.remote_address}")
    finally:
        connected_clients.remove(websocket)

async def main():
    """Starts the robust WebSocket and HTTP server."""
    print(f"🚀 Starting mock backend simulator on ws://{HOST}:{PORT}")
    print(f"   - WebSocket stream available at /")
    print(f"   - AI Insights API available at POST http://{HOST}:{PORT}/api/get-insights")
    
    async with websockets.serve(
        handler,
        HOST,
        PORT,
        process_request=process_request
    ):
        await asyncio.Future()  # Run forever

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n🛑 Server stopped by user.")