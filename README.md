# NetWatch — Network Monitoring Dashboard

A network monitoring dashboard built to explore network engineering, infrastructure monitoring, and automation.

NetWatch provides centralized visibility into network devices, telemetry, interface status, network topology, and alerts.

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | Python, Flask |
| Frontend | React, TypeScript |
| Build Tool | Vite |
| Database | SQLite |
| Network Automation | Netmiko, SSH |
| Network Monitoring | ICMP, SNMP |
| Testing | Pytest |
| Version Control | Git, GitHub |

## Features

- Network device inventory management
- Device reachability and polling status
- CPU, memory, latency, and packet-loss monitoring
- Interface and network topology monitoring
- Alert management and lifecycle tracking
- Telemetry freshness detection
- Simulated polling for development and testing
- REST API integration between frontend and backend

## Architecture

- **Frontend:** React and TypeScript dashboard served through Vite.
- **Backend:** Flask API handles device monitoring, polling, and application logic.
- **Database:** SQLite stores device inventory, polling history, interfaces, topology, and alerts.
- **Collectors:** Network data collection through ICMP, SSH, and SNMP where configured.

## Project Structure

```text
netwatch-dashboard/
├── netpulse/
│   ├── api/
│   ├── collectors/
│   ├── db/
│   └── services/
├── src/
│   ├── components/
│   ├── pages/
│   ├── api/
│   └── types/
├── tests/
├── templates/
├── app.py
├── database.py
├── poller.py
├── package.json
├── requirements.txt
├── .env.example
└── README.md
```

## Getting Started

### 1. Clone the repository

```bash
git clone https://github.com/znandaonz/netwatch-dashboard.git
cd netwatch-dashboard
```

### 2. Set up Python

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 3. Configure environment variables

Copy `.env.example` to `.env` and configure the required settings.

For development without physical network devices, simulated polling can be enabled.

### 4. Install frontend dependencies

```powershell
npm ci
```

### 5. Start the backend

```powershell
python app.py
```

Backend: `http://localhost:5000`

### 6. Start the frontend

Open another terminal:

```powershell
npm run dev
```

Frontend: `http://localhost:3000`

## Run Tests

```powershell
python -m pytest -v
```

## Project Status

NetWatch is an actively developed learning and portfolio project focused on network engineering, monitoring reliability, infrastructure, and automation.

Features and architecture may evolve as development continues.

## Author

**Zwe Nanda Thu**

GitHub: [@znandaonz](https://github.com/znandaonz)