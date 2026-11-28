-- SQLite-compatible schema mirroring database/schema.sql for local testing without MySQL
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'citizen' CHECK (role IN ('citizen', 'staff', 'admin')),
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_users_role ON users(role);
CREATE INDEX IF NOT EXISTS idx_users_active ON users(is_active);

CREATE TABLE IF NOT EXISTS waste_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    assigned_to INTEGER NULL,
    location TEXT NOT NULL,
    normalized_location TEXT NOT NULL,
    latitude REAL NULL,
    longitude REAL NULL,
    description TEXT NULL,
    image_path TEXT NULL,
    overflow_level TEXT NOT NULL DEFAULT 'medium' CHECK (overflow_level IN ('low', 'medium', 'high', 'critical')),
    overflow_percentage INTEGER NOT NULL CHECK (overflow_percentage BETWEEN 0 AND 100),
    waste_category TEXT NOT NULL DEFAULT 'Pending Review' CHECK (waste_category IN ('Plastic', 'Paper', 'Metal', 'Glass', 'Organic', 'Cardboard', 'Pending Review')),
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'assigned', 'in_progress', 'collected', 'rejected')),
    priority_score REAL NOT NULL DEFAULT 0.0,
    priority_level TEXT NOT NULL DEFAULT 'low' CHECK (priority_level IN ('low', 'medium', 'high')),
    priority_explanation TEXT NOT NULL DEFAULT '',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    collected_at DATETIME NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY (assigned_to) REFERENCES users(id) ON DELETE SET NULL ON UPDATE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_reports_user_id ON waste_reports(user_id);
CREATE INDEX IF NOT EXISTS idx_reports_assigned_to ON waste_reports(assigned_to);
CREATE INDEX IF NOT EXISTS idx_reports_status ON waste_reports(status);
CREATE INDEX IF NOT EXISTS idx_reports_priority ON waste_reports(priority_level, priority_score);
CREATE INDEX IF NOT EXISTS idx_reports_norm_location ON waste_reports(normalized_location);
CREATE INDEX IF NOT EXISTS idx_reports_category ON waste_reports(waste_category);
CREATE INDEX IF NOT EXISTS idx_reports_created_at ON waste_reports(created_at);

CREATE TABLE IF NOT EXISTS waste_predictions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    report_id INTEGER NOT NULL UNIQUE,
    predicted_category TEXT NULL CHECK (predicted_category IS NULL OR predicted_category IN ('Plastic', 'Paper', 'Metal', 'Glass', 'Organic', 'Cardboard')),
    confidence_score REAL NOT NULL DEFAULT 0.0,
    model_version TEXT NOT NULL DEFAULT 'unavailable',
    model_available INTEGER NOT NULL DEFAULT 0,
    needs_manual_review INTEGER NOT NULL DEFAULT 1,
    manual_category TEXT NULL CHECK (manual_category IS NULL OR manual_category IN ('Plastic', 'Paper', 'Metal', 'Glass', 'Organic', 'Cardboard')),
    reviewed_by INTEGER NULL,
    review_notes TEXT NULL,
    reviewed_at DATETIME NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (report_id) REFERENCES waste_reports(id) ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY (reviewed_by) REFERENCES users(id) ON DELETE SET NULL ON UPDATE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_predictions_manual_review ON waste_predictions(needs_manual_review);
CREATE INDEX IF NOT EXISTS idx_predictions_reviewer ON waste_predictions(reviewed_by);

CREATE TABLE IF NOT EXISTS collection_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    report_id INTEGER NOT NULL,
    staff_id INTEGER NOT NULL,
    previous_status TEXT NOT NULL CHECK (previous_status IN ('pending', 'assigned', 'in_progress', 'collected', 'rejected')),
    new_status TEXT NOT NULL CHECK (new_status IN ('pending', 'assigned', 'in_progress', 'collected', 'rejected')),
    notes TEXT NOT NULL DEFAULT '',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (report_id) REFERENCES waste_reports(id) ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY (staff_id) REFERENCES users(id) ON DELETE RESTRICT ON UPDATE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_logs_report_id ON collection_logs(report_id);
CREATE INDEX IF NOT EXISTS idx_logs_staff_id ON collection_logs(staff_id);
CREATE INDEX IF NOT EXISTS idx_logs_created_at ON collection_logs(created_at);

CREATE TABLE IF NOT EXISTS collection_schedules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    report_id INTEGER NOT NULL,
    staff_id INTEGER NOT NULL,
    scheduled_at DATETIME NOT NULL,
    route_order INTEGER NOT NULL DEFAULT 0,
    notes TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'scheduled' CHECK (status IN ('scheduled', 'cancelled', 'completed')),
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (report_id) REFERENCES waste_reports(id) ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY (staff_id) REFERENCES users(id) ON DELETE RESTRICT ON UPDATE CASCADE
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_collection_schedule_report ON collection_schedules(report_id);
CREATE INDEX IF NOT EXISTS idx_collection_schedule_staff ON collection_schedules(staff_id);
CREATE INDEX IF NOT EXISTS idx_collection_schedule_time ON collection_schedules(scheduled_at);
