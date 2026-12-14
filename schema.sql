-- SQLite schema (also created automatically by database.py)
CREATE TABLE projects (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  project_name TEXT NOT NULL UNIQUE,
  budget INTEGER NOT NULL,
  deadline INTEGER NOT NULL,
  available_workers INTEGER NOT NULL,
  available_equipment INTEGER NOT NULL,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE tasks (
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
);
CREATE TABLE optimization_results (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  project_id INTEGER NOT NULL,
  solver_status TEXT NOT NULL,
  completion_days INTEGER,
  total_cost INTEGER,
  result_json TEXT NOT NULL,
  saved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
);
