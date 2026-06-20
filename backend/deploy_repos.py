#!/usr/bin/env python3
"""Deploy 3 repos sequentially."""
import subprocess, sys, json, time
from pathlib import Path

REPOS = [
    # {"url": "https://github.com/Icecubesaad/rust-app-devops-test.git"},
    {"url": "https://github.com/Icecubesaad/laravel-app-devops-test.git", "env": {"APP_KEY": "base64:uJQngWkHPSjPHNh6zJ8eZKR9i1vQnLmCpTcDqB4sX7Y=", "APP_ENV": "production", "DB_CONNECTION": "sqlite", "DB_DATABASE": "/var/www/html/database/database.sqlite", "APP_URL": "http://PLACEHOLDER_URL"}},
    # {"url": "https://github.com/Icecubesaad/fastapi-devops-test.git"},
]

base = Path(__file__).resolve().parent
for r in REPOS:
    print(f"\n{'='*50}\nDeploying {r['url']}\n{'='*50}")
    cmd = [sys.executable, str(base / "run_fullstack_pipeline.py"), "--repo-url", r["url"]]
    if "env" in r:
        cmd += ["--env-json", json.dumps(r["env"])]
    result = subprocess.run(cmd, cwd=str(base))
    if result.returncode != 0:
        print(f"FAILED: {r['url']}")
    time.sleep(5)
print("\nAll repos processed.")
