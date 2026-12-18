import express from 'express';
import fs from 'node:fs';
import path from 'node:path';
import {DatabaseSync} from 'node:sqlite';
import {fileURLToPath} from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

interface DeviceConfig {
  name: string;
  ip: string;
}

interface PollRow {
  id: number;
  device_name: string;
  device_ip: string;
  timestamp: string;
  reachable: number;
  cpu_5s: number | null;
  cpu_1m: number | null;
  cpu_5m: number | null;
  interfaces_up: number | null;
  interfaces_down: number | null;
  uptime: string | null;
  error: string | null;
}

const PORT = 3000;
const DEVICES_PATH = path.resolve(__dirname, 'devices.json');
const DB_PATH = path.resolve(__dirname, 'network_monitor.db');

// Open SQLite database (shared schema with database.py)
const db = new DatabaseSync(DB_PATH);

db.exec(`
  CREATE TABLE IF NOT EXISTS polls (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_name TEXT NOT NULL,
    device_ip TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    reachable INTEGER NOT NULL,
    cpu_5s REAL,
    cpu_1m REAL,
    cpu_5m REAL,
    interfaces_up INTEGER,
    interfaces_down INTEGER,
    uptime TEXT,
    error TEXT
  );
  CREATE INDEX IF NOT EXISTS idx_polls_device_time
  ON polls (device_name, id DESC);
`);

function loadDevices(): DeviceConfig[] {
  const raw = fs.readFileSync(DEVICES_PATH, 'utf-8');
  const parsed = JSON.parse(raw) as unknown;
  if (!Array.isArray(parsed)) {
    return [];
  }
  return parsed.filter(
    (item): item is DeviceConfig =>
      typeof item === 'object' &&
      item !== null &&
      typeof (item as DeviceConfig).name === 'string' &&
      typeof (item as DeviceConfig).ip === 'string',
  );
}

const insertPollStmt = db.prepare(`
  INSERT INTO polls (
    device_name,
    device_ip,
    timestamp,
    reachable,
    cpu_5s,
    cpu_1m,
    cpu_5m,
    interfaces_up,
    interfaces_down,
    uptime,
    error
  )
  VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
`);

const latestForDeviceStmt = db.prepare(`
  SELECT
    id, device_name, device_ip, timestamp, reachable,
    cpu_5s, cpu_1m, cpu_5m, interfaces_up, interfaces_down, uptime, error
  FROM polls
  WHERE device_name = ?
  ORDER BY id DESC
  LIMIT 1
`);

const historyForDeviceStmt = db.prepare(`
  SELECT
    id, device_name, device_ip, timestamp, reachable,
    cpu_5s, cpu_1m, cpu_5m, interfaces_up, interfaces_down, uptime, error
  FROM polls
  WHERE device_name = ?
  ORDER BY id DESC
  LIMIT ?
`);

const countPollsStmt = db.prepare(`SELECT COUNT(*) as total FROM polls`);

// Baseline profiles so the preview accurately demonstrates Cisco IOS metrics & error handling
const DEVICE_BASELINES: Record<
  string,
  {
    baseCpu: number;
    up: number;
    down: number;
    uptime: string;
    offline?: boolean;
    errorMsg?: string;
  }
> = {
  'Core-Router-01': {baseCpu: 24, up: 18, down: 2, uptime: '42d 11h 18m'},
  'Dist-Switch-01': {baseCpu: 74, up: 44, down: 4, uptime: '19d 04h 52m'},
  'Dist-Switch-02': {baseCpu: 19, up: 40, down: 8, uptime: '19d 04h 49m'},
  'Edge-Gateway-01': {baseCpu: 86, up: 8, down: 0, uptime: '87d 22h 05m'},
  'Access-Switch-Lab': {baseCpu: 14, up: 16, down: 8, uptime: '6d 15h 31m'},
  'Branch-Router-02': {
    baseCpu: 0,
    up: 0,
    down: 0,
    uptime: '',
    offline: true,
    errorMsg: 'NetmikoTimeoutException: TCP connection to 192.168.50.1:22 timed out after 10s',
  },
};

function generateSamplePoll(device: DeviceConfig, timestampIso: string, stepIndex: number): void {
  const profile = DEVICE_BASELINES[device.name] ?? {
    baseCpu: 22,
    up: 12,
    down: 2,
    uptime: '14d 08h 10m',
  };

  if (profile.offline) {
    insertPollStmt.run(
      device.name,
      device.ip,
      timestampIso,
      0,
      null,
      null,
      null,
      null,
      null,
      null,
      profile.errorMsg ?? `SSH timeout connecting to ${device.ip}:22`,
    );
    return;
  }

  // Smooth wave + small jitter for realistic CPU 5s / 1m / 5m behavior
  const wave = Math.sin(stepIndex / 6) * 8;
  const jitter = (Math.random() - 0.5) * 9;
  const cpu5s = Number(Math.min(96, Math.max(4, profile.baseCpu + wave + jitter)).toFixed(1));
  const cpu1m = Number(Math.min(95, Math.max(4, profile.baseCpu + wave * 0.65)).toFixed(1));
  const cpu5m = Number(Math.min(95, Math.max(4, profile.baseCpu + wave * 0.35)).toFixed(1));

  insertPollStmt.run(
    device.name,
    device.ip,
    timestampIso,
    1,
    cpu5s,
    cpu1m,
    cpu5m,
    profile.up,
    profile.down,
    profile.uptime,
    null,
  );
}

let pollCounter = 60;

function seedInitialPollsIfEmpty(): void {
  const row = countPollsStmt.get() as {total: number} | undefined;
  if (row && row.total > 0) {
    return;
  }

  const devices = loadDevices();
  const now = Date.now();
  // Seed 60 polls spaced 60 seconds apart so the 60-poll CPU chart is populated on boot
  for (let i = 59; i >= 0; i -= 1) {
    const ts = new Date(now - i * 60_000).toISOString();
    const step = 60 - i;
    for (const device of devices) {
      generateSamplePoll(device, ts, step);
    }
  }
}

function runPollCycle(): void {
  pollCounter += 1;
  const devices = loadDevices();
  const ts = new Date().toISOString();
  for (const device of devices) {
    generateSamplePoll(device, ts, pollCounter);
  }
}

function formatPollRow(row: PollRow) {
  return {
    id: row.id,
    device_name: row.device_name,
    device_ip: row.device_ip,
    timestamp: row.timestamp,
    reachable: Boolean(row.reachable),
    cpu_5s: row.cpu_5s,
    cpu_1m: row.cpu_1m,
    cpu_5m: row.cpu_5m,
    interfaces_up: row.interfaces_up,
    interfaces_down: row.interfaces_down,
    uptime: row.uptime,
    error: row.error,
  };
}

seedInitialPollsIfEmpty();

// Run background poll cycle every 60 seconds (matching APScheduler in app.py)
const pollIntervalMs = Number(process.env.POLL_INTERVAL_SECONDS ?? '60') * 1000;
const backgroundTimer = setInterval(runPollCycle, pollIntervalMs);
backgroundTimer.unref();

async function startServer(): Promise<void> {
  const app = express();
  app.use(express.json());

  // GET /api/devices/latest — latest data for every device
  app.get('/api/devices/latest', (_req, res) => {
    const devices = loadDevices();
    const results = devices.map((device) => {
      const row = latestForDeviceStmt.get(device.name) as PollRow | undefined;
      if (!row) {
        return {
          device_name: device.name,
          device_ip: device.ip,
          timestamp: null,
          reachable: false,
          cpu_5s: null,
          cpu_1m: null,
          cpu_5m: null,
          interfaces_up: 0,
          interfaces_down: 0,
          uptime: null,
          error: 'Waiting for first poll cycle...',
        };
      }
      return formatPollRow(row);
    });
    res.json(results);
  });

  // GET /api/history/:device — recent history (last 60 polls) for one device
  app.get('/api/history/:device', (req, res) => {
    const deviceName = req.params.device;
    const devices = loadDevices();
    const exists = devices.some((d) => d.name === deviceName);

    if (!exists) {
      res.status(404).json({error: `Unknown device: ${deviceName}`});
      return;
    }

    const rows = historyForDeviceStmt.all(deviceName, 60) as unknown as PollRow[];
    // Reverse to chronological oldest -> newest order for Chart.js
    const chronological = rows.reverse().map(formatPollRow);
    res.json(chronological);
  });

  // POST /api/poll — trigger an immediate poll cycle
  app.post('/api/poll', (_req, res) => {
    runPollCycle();
    res.json({status: 'completed'});
  });

  // Serve Vite dev middleware in development or static dist/ in production
  if (process.env.NODE_ENV === 'production') {
    const distDir = path.resolve(__dirname, 'dist');
    app.use(express.static(distDir));
    app.get('*', (_req, res) => {
      res.sendFile(path.join(distDir, 'index.html'));
    });
  } else {
    const {createServer: createViteServer} = await import('vite');
    const vite = await createViteServer({
      server: {middlewareMode: true},
      appType: 'spa',
    });
    app.use(vite.middlewares);
  }

  app.listen(PORT, '0.0.0.0', () => {
    console.log(`NetPulse Monitor server listening on http://localhost:${PORT}`);
  });
}

startServer();
