"""
app.py — Main Flask application entrypoint for NetPulse Monitor.

Serves the unified NOC REST API (`/api/*`), runs the non-blocking APScheduler
background polling worker, and serves the built React SPA (`dist/`) in
production (falling back to `templates/index.html` if `dist/` is not built).

Run locally with:
    python app.py
"""

from pathlib import Path
from typing import Optional

from flask import Flask, jsonify, render_template, request, send_from_directory

from netpulse.api import create_api_blueprint
from netpulse.config import AppConfig, BASE_DIR, load_config
from netpulse.db import init_db
from netpulse.logging_config import configure_logging
from netpulse.services.scheduler import start_scheduler


def create_app(config: Optional[AppConfig] = None, start_jobs: bool = False) -> Flask:
    """Create and configure the Flask application."""
    cfg = config or load_config()
    configure_logging(cfg.log_level, cfg.log_format)
    init_db(cfg.db_path, cfg.devices_file)

    flask_app = Flask(__name__)
    flask_app.config["NETPULSE_CONFIG"] = cfg
    flask_app.register_blueprint(create_api_blueprint(cfg))

    @flask_app.after_request
    def restrict_local_cors(response):
        origin = request.headers.get("Origin")
        if origin and origin in cfg.cors_allowed_origins:
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Access-Control-Allow-Methods"] = "GET, POST, PATCH, DELETE, OPTIONS"
            response.headers["Access-Control-Allow-Headers"] = "Content-Type"
            response.headers["Vary"] = "Origin"
        return response

    dist_dir = Path(BASE_DIR) / "dist"

    @flask_app.route("/", defaults={"path": ""})
    @flask_app.route("/<path:path>")
    def serve_frontend(path: str):
        if path.startswith("api/"):
            return jsonify({"error": "Not found"}), 404

        if (dist_dir / "index.html").exists():
            candidate = (dist_dir / path).resolve()
            if path and str(candidate).startswith(str(dist_dir.resolve())) and candidate.is_file():
                return send_from_directory(dist_dir, path)
            return send_from_directory(dist_dir, "index.html")

        return render_template("index.html")

    if start_jobs:
        flask_app.extensions["netpulse_scheduler"] = start_scheduler(cfg)

    return flask_app


if __name__ == "__main__":
    runtime_config = load_config()
    app = create_app(runtime_config, start_jobs=True)
    app.run(
        host=runtime_config.host,
        port=runtime_config.port,
        debug=runtime_config.flask_debug,
        use_reloader=False,
    )
