import sqlite3
import json
from pathlib import Path

DB_PATH = Path(__file__).with_name("construction.db")


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_database():
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_name TEXT NOT NULL UNIQUE,
                budget INTEGER NOT NULL,
                deadline INTEGER NOT NULL,
                available_workers INTEGER NOT NULL,
                available_equipment INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL,
                task_order INTEGER NOT NULL,
                task_name TEXT NOT NULL,
                predecessors TEXT,
                standard_days INTEGER,
                fast_days INTEGER,
                workers INTEGER,
                equipment_units INTEGER,
                labor_rate_per_worker_day INTEGER,
                equipment_rate_standard INTEGER,
                equipment_rate_fast INTEGER,
                material_cost INTEGER,
                FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS optimization_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL,
                solver_status TEXT NOT NULL,
                completion_days INTEGER,
                total_cost INTEGER,
                result_json TEXT NOT NULL,
                saved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
            )
        """)
        conn.execute("PRAGMA foreign_keys = ON")


def list_projects():
    with get_connection() as conn:
        return conn.execute(
            "SELECT project_name, updated_at FROM projects ORDER BY updated_at DESC"
        ).fetchall()


def save_project(name, budget, deadline, workers, equipment, task_df):
    records = task_df.fillna("").to_dict(orient="records")
    with get_connection() as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute(
            """
            INSERT INTO projects
                (project_name, budget, deadline, available_workers, available_equipment, updated_at)
            VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(project_name) DO UPDATE SET
                budget=excluded.budget,
                deadline=excluded.deadline,
                available_workers=excluded.available_workers,
                available_equipment=excluded.available_equipment,
                updated_at=CURRENT_TIMESTAMP
        """,
            (name, int(budget), int(deadline), int(workers), int(equipment)),
        )
        project_id = conn.execute(
            "SELECT id FROM projects WHERE project_name=?", (name,)
        ).fetchone()["id"]
        conn.execute("DELETE FROM tasks WHERE project_id=?", (project_id,))
        for order, row in enumerate(records):
            conn.execute(
                """
                INSERT INTO tasks (
                    project_id, task_order, task_name, predecessors, standard_days, fast_days,
                    workers, equipment_units, labor_rate_per_worker_day,
                    equipment_rate_standard, equipment_rate_fast, material_cost
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
                (
                    project_id,
                    order,
                    str(row.get("task", "")),
                    str(row.get("predecessors", "")),
                    int(row.get("standard_days", 1) or 1),
                    int(row.get("fast_days", 1) or 1),
                    int(row.get("workers", 1) or 1),
                    int(row.get("equipment_units", 0) or 0),
                    int(row.get("labor_rate_per_worker_day", 0) or 0),
                    int(row.get("equipment_rate_standard", 0) or 0),
                    int(row.get("equipment_rate_fast", 0) or 0),
                    int(row.get("material_cost", 0) or 0),
                ),
            )
        return project_id


def load_project(name):
    with get_connection() as conn:
        project = conn.execute(
            "SELECT * FROM projects WHERE project_name=?", (name,)
        ).fetchone()
        if not project:
            return None
        rows = conn.execute(
            "SELECT * FROM tasks WHERE project_id=? ORDER BY task_order",
            (project["id"],),
        ).fetchall()
        latest = conn.execute(
            """
            SELECT * FROM optimization_results WHERE project_id=?
            ORDER BY saved_at DESC, id DESC LIMIT 1
        """,
            (project["id"],),
        ).fetchone()
    task_rows = [
        {
            "task": r["task_name"],
            "predecessors": r["predecessors"] or "",
            "standard_days": r["standard_days"],
            "fast_days": r["fast_days"],
            "workers": r["workers"],
            "equipment_units": r["equipment_units"],
            "labor_rate_per_worker_day": r["labor_rate_per_worker_day"],
            "equipment_rate_standard": r["equipment_rate_standard"],
            "equipment_rate_fast": r["equipment_rate_fast"],
            "material_cost": r["material_cost"],
        }
        for r in rows
    ]
    saved_result = json.loads(latest["result_json"]) if latest else None
    return dict(project), task_rows, saved_result


def save_optimization(project_name, totals, schedule):
    with get_connection() as conn:
        project = conn.execute(
            "SELECT id FROM projects WHERE project_name=?", (project_name,)
        ).fetchone()
        if not project:
            raise ValueError(
                "Save the project inputs first, then save the optimization result."
            )
        payload = {"totals": totals, "schedule": schedule}
        conn.execute(
            """
            INSERT INTO optimization_results
                (project_id, solver_status, completion_days, total_cost, result_json)
            VALUES (?, ?, ?, ?, ?)
        """,
            (
                project["id"],
                str(totals["status"]),
                int(totals["completion"]),
                int(totals["cost"]),
                json.dumps(payload),
            ),
        )


def delete_project(name):
    with get_connection() as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("DELETE FROM projects WHERE project_name=?", (name,))
