# NetPulse Monitor — Cisco IOS Network Monitoring Dashboard

A clean, beginner-friendly network monitoring dashboard built as a student portfolio project.

## Tech Stack

- **Backend**: Python + Flask + APScheduler (60-second background polling)
- **Device Polling**: Netmiko (SSH for Cisco IOS)
- **Database**: SQLite (`network_monitor.db`)
- **Frontend**: Single HTML page (`templates/index.html`) with Tailwind CSS (CDN), vanilla JavaScript, and Chart.js

## Project Files

- `app.py` — Flask server, API routes, and APScheduler background job
- `poller.py` — Netmiko SSH connection logic and Cisco IOS CLI output parsers
- `database.py` — SQLite schema initialization and parameterized query helpers
- `devices.json` — List of monitored Cisco IOS devices (`name`, `ip`)
- `templates/index.html` — Responsive dark/light dashboard UI with Chart.js CPU history
- `requirements.txt` — Python package dependencies

## Quick Start (Python / Flask)

1. Create and activate a virtual environment:
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   ```
2. Install Python dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Copy `.env.example` to `.env` and add your Cisco SSH credentials:
   ```bash
   cp .env.example .env
   ```
   *(If you don't have physical Cisco routers handy, set `SIMULATE_POLLING=true` in `.env` to test the UI locally.)*
4. Start the Flask app:
   ```bash
   python app.py
   ```
5. Open `http://localhost:5000` in your browser.

## API Endpoints

- `GET /api/devices/latest` — Latest poll status, CPU (5s / 1m / 5m), interface counts, uptime, and errors for every device
- `GET /api/history/<device>` — Last 60 poll records for a specific device
- `POST /api/poll` — Trigger an immediate polling cycle
