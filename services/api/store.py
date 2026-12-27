"""Local SQLite persistence and atomic, immutable suite imports."""
import json
import os
import sqlite3
import stat
from contextlib import contextmanager
from pathlib import Path

from services.worker.checks import RECIPES, generate

SCHEMA = """
CREATE TABLE IF NOT EXISTS cases (
    id TEXT NOT NULL, version INTEGER NOT NULL, body TEXT NOT NULL,
    PRIMARY KEY (id, version)
);
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY, created TEXT NOT NULL, status TEXT NOT NULL,
    snapshot TEXT NOT NULL, results TEXT
);
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY REFERENCES runs(id), total INTEGER NOT NULL,
    done INTEGER NOT NULL DEFAULT 0, cancel INTEGER NOT NULL DEFAULT 0,
    deadline REAL NOT NULL, error TEXT
);
CREATE TABLE IF NOT EXISTS trials (
    run_id TEXT NOT NULL REFERENCES jobs(id), position INTEGER NOT NULL, body TEXT NOT NULL,
    PRIMARY KEY (run_id, position)
);
CREATE TABLE IF NOT EXISTS inference_trials (
    run_id TEXT NOT NULL REFERENCES jobs(id), position INTEGER NOT NULL,
    evidence_type TEXT NOT NULL CHECK(evidence_type IN ('mock-inference', 'simulated-inference', 'provider-inference')),
    body TEXT NOT NULL,
    PRIMARY KEY (run_id, position)
);
CREATE TABLE IF NOT EXISTS research_applications (
    id TEXT PRIMARY KEY, body TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS research_findings (
    id INTEGER PRIMARY KEY, body TEXT NOT NULL, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS source_reviews (
    finding_id TEXT NOT NULL, source_sha256 TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('reviewed', 'dismissed', 'needs-review')),
    created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS usage (
    id INTEGER PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs(id),
    created REAL NOT NULL, charged INTEGER NOT NULL, status TEXT NOT NULL,
    input_tokens INTEGER, output_tokens INTEGER
);
CREATE TABLE IF NOT EXISTS capacity_waits (
    run_id TEXT PRIMARY KEY REFERENCES runs(id), until REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS benchmark_plans (
    id TEXT PRIMARY KEY, body TEXT NOT NULL, created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS operator_approvals (
    id TEXT PRIMARY KEY, request_hash TEXT NOT NULL, expires REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS gateway_calls (
    run_id TEXT NOT NULL REFERENCES jobs(id), position INTEGER NOT NULL,
    PRIMARY KEY (run_id, position)
);
CREATE TABLE IF NOT EXISTS retests (
    original TEXT NOT NULL REFERENCES runs(id), retest TEXT NOT NULL REFERENCES runs(id),
    created TEXT NOT NULL, PRIMARY KEY (original, retest), CHECK(original <> retest)
);
CREATE TABLE IF NOT EXISTS controls (name TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS job_events (
    sequence INTEGER PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs(id),
    state TEXT NOT NULL, at TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS job_enter AFTER INSERT ON runs
WHEN NEW.status = 'queued'
BEGIN INSERT INTO job_events(run_id, state, at) VALUES (NEW.id, NEW.status, NEW.created); END;
CREATE TRIGGER IF NOT EXISTS job_transition AFTER UPDATE OF status ON runs
WHEN NEW.status <> OLD.status
BEGIN INSERT INTO job_events(run_id, state, at)
VALUES (NEW.id, NEW.status, strftime('%Y-%m-%dT%H:%M:%fZ', 'now')); END;
CREATE TRIGGER IF NOT EXISTS immutable_case_update BEFORE UPDATE ON cases
BEGIN SELECT RAISE(ABORT, 'immutable case'); END;
CREATE TRIGGER IF NOT EXISTS immutable_case_delete BEFORE DELETE ON cases
BEGIN SELECT RAISE(ABORT, 'immutable case'); END;
CREATE TRIGGER IF NOT EXISTS immutable_snapshot BEFORE UPDATE OF snapshot ON runs
BEGIN SELECT RAISE(ABORT, 'immutable snapshot'); END;
CREATE TABLE IF NOT EXISTS reviews (
    run_id TEXT NOT NULL REFERENCES runs(id), result_index INTEGER NOT NULL,
    created TEXT NOT NULL, decision TEXT NOT NULL, notes TEXT NOT NULL
);
"""


def private_directory():
    directory = Path(os.environ.get("BTP_DATA", ".btp-local"))
    directory.mkdir(mode=0o700, exist_ok=True)
    info = directory.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise RuntimeError("The evidence directory must be owned by the operator and private")
    return directory


@contextmanager
def connection():
    path = private_directory() / "research.sqlite3"
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise RuntimeError("The evidence database must be owned by the operator and private")
    finally:
        os.close(fd)
    db = sqlite3.connect(path, timeout=1.0)
    db.row_factory = sqlite3.Row
    try:
        with db:
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("PRAGMA recursive_triggers = ON")
            yield db
    finally:
        db.close()


def save_cases(db, cases):
    for case in cases:
        body = json.dumps(case.model_dump(), sort_keys=True)
        db.execute("INSERT OR IGNORE INTO cases VALUES (?, ?, ?)", (case.id, case.version, body))
        existing = db.execute(
            "SELECT body FROM cases WHERE id = ? AND version = ?", (case.id, case.version)
        ).fetchone()
        if existing["body"] != body:
            raise ValueError("Case versions are immutable. Choose a new version.")



V5 = '''
CREATE TABLE IF NOT EXISTS dataset_releases(
 name TEXT PRIMARY KEY, digest TEXT NOT NULL, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS run_manifests(
 run_id TEXT PRIMARY KEY REFERENCES jobs(id), digest TEXT NOT NULL, comparison TEXT NOT NULL, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS planned_slots(
 run_id TEXT REFERENCES run_manifests(run_id), position INTEGER, pair_key TEXT NOT NULL, variant TEXT NOT NULL,
 PRIMARY KEY(run_id,position), UNIQUE(run_id,pair_key,variant));
CREATE TABLE IF NOT EXISTS observation_events(
 run_id TEXT, position INTEGER, sequence INTEGER, body TEXT NOT NULL, PRIMARY KEY(run_id,position,sequence),
 FOREIGN KEY(run_id,position) REFERENCES planned_slots(run_id,position));
CREATE TABLE IF NOT EXISTS regression_baselines(
 digest TEXT PRIMARY KEY, run_id TEXT REFERENCES run_manifests(run_id), body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS regression_reports(
 digest TEXT PRIMARY KEY, baseline TEXT REFERENCES regression_baselines(digest),
 candidate TEXT REFERENCES run_manifests(run_id), body TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS usage_run ON usage(run_id);
''' + "".join(f'''CREATE TRIGGER IF NOT EXISTS freeze_{table}_{op} BEFORE {op} ON {table}
BEGIN SELECT RAISE(ABORT, 'immutable evidence'); END;
''' for table in ("dataset_releases", "run_manifests", "planned_slots", "observation_events",
                  "regression_baselines", "regression_reports") for op in ("UPDATE", "DELETE"))


def initialize():
    with connection() as db:
        revision = db.execute("PRAGMA user_version").fetchone()[0]
        if revision > 5:
            raise RuntimeError("Unsupported evidence schema")
        db.executescript("BEGIN IMMEDIATE;\n" + SCHEMA + V5)
        save_cases(db, [generate(fixture, f"builtin-{fixture}") for fixture in RECIPES])
        if db.execute("PRAGMA foreign_key_check").fetchone():
            raise RuntimeError("Evidence integrity check failed")
        db.execute("PRAGMA user_version = 5")
