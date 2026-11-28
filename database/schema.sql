-- EcoTrack AI MySQL Database Schema
-- Target: MySQL 8.0+ / MariaDB 10.6+

CREATE DATABASE IF NOT EXISTS ecotrack_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE ecotrack_db;

CREATE TABLE IF NOT EXISTS users (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    full_name VARCHAR(120) NOT NULL,
    email VARCHAR(190) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('citizen', 'staff', 'admin') NOT NULL DEFAULT 'citizen',
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_users_email (email),
    KEY idx_users_role (role),
    KEY idx_users_active (is_active)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS waste_reports (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    user_id BIGINT UNSIGNED NOT NULL,
    assigned_to BIGINT UNSIGNED NULL,
    location VARCHAR(255) NOT NULL,
    normalized_location VARCHAR(255) NOT NULL,
    latitude DECIMAL(9, 6) NULL,
    longitude DECIMAL(9, 6) NULL,
    description TEXT NULL,
    image_path VARCHAR(255) NULL,
    overflow_level ENUM('low', 'medium', 'high', 'critical') NOT NULL DEFAULT 'medium',
    overflow_percentage TINYINT UNSIGNED NOT NULL,
    waste_category ENUM('Plastic', 'Paper', 'Metal', 'Glass', 'Organic', 'Cardboard', 'Pending Review') NOT NULL DEFAULT 'Pending Review',
    status ENUM('pending', 'assigned', 'in_progress', 'collected', 'rejected') NOT NULL DEFAULT 'pending',
    priority_score DECIMAL(5, 2) NOT NULL DEFAULT 0.00,
    priority_level ENUM('low', 'medium', 'high') NOT NULL DEFAULT 'low',
    priority_explanation VARCHAR(500) NOT NULL DEFAULT '',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    collected_at TIMESTAMP NULL DEFAULT NULL,
    PRIMARY KEY (id),
    KEY idx_reports_user_id (user_id),
    KEY idx_reports_assigned_to (assigned_to),
    KEY idx_reports_status (status),
    KEY idx_reports_priority (priority_level, priority_score),
    KEY idx_reports_norm_location (normalized_location),
    KEY idx_reports_category (waste_category),
    KEY idx_reports_created_at (created_at),
    CONSTRAINT fk_reports_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_reports_assigned FOREIGN KEY (assigned_to) REFERENCES users (id) ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS waste_predictions (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    report_id BIGINT UNSIGNED NOT NULL,
    predicted_category ENUM('Plastic', 'Paper', 'Metal', 'Glass', 'Organic', 'Cardboard') NULL,
    confidence_score DECIMAL(5, 4) NOT NULL DEFAULT 0.0000,
    model_version VARCHAR(80) NOT NULL DEFAULT 'unavailable',
    model_available TINYINT(1) NOT NULL DEFAULT 0,
    needs_manual_review TINYINT(1) NOT NULL DEFAULT 1,
    manual_category ENUM('Plastic', 'Paper', 'Metal', 'Glass', 'Organic', 'Cardboard') NULL,
    reviewed_by BIGINT UNSIGNED NULL,
    review_notes VARCHAR(500) NULL,
    reviewed_at TIMESTAMP NULL DEFAULT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_predictions_report (report_id),
    KEY idx_predictions_manual_review (needs_manual_review),
    KEY idx_predictions_reviewer (reviewed_by),
    CONSTRAINT fk_predictions_report FOREIGN KEY (report_id) REFERENCES waste_reports (id) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_predictions_reviewer FOREIGN KEY (reviewed_by) REFERENCES users (id) ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS collection_logs (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    report_id BIGINT UNSIGNED NOT NULL,
    staff_id BIGINT UNSIGNED NOT NULL,
    previous_status ENUM('pending', 'assigned', 'in_progress', 'collected', 'rejected') NOT NULL,
    new_status ENUM('pending', 'assigned', 'in_progress', 'collected', 'rejected') NOT NULL,
    notes VARCHAR(500) NOT NULL DEFAULT '',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    KEY idx_logs_report_id (report_id),
    KEY idx_logs_staff_id (staff_id),
    KEY idx_logs_created_at (created_at),
    CONSTRAINT fk_logs_report FOREIGN KEY (report_id) REFERENCES waste_reports (id) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_logs_staff FOREIGN KEY (staff_id) REFERENCES users (id) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS collection_schedules (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    report_id BIGINT UNSIGNED NOT NULL,
    staff_id BIGINT UNSIGNED NOT NULL,
    scheduled_at DATETIME NOT NULL,
    route_order INT UNSIGNED NOT NULL DEFAULT 0,
    notes VARCHAR(500) NOT NULL DEFAULT '',
    status ENUM('scheduled', 'cancelled', 'completed') NOT NULL DEFAULT 'scheduled',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_collection_schedule_report (report_id),
    KEY idx_collection_schedule_staff (staff_id),
    KEY idx_collection_schedule_time (scheduled_at),
    CONSTRAINT fk_schedule_report FOREIGN KEY (report_id) REFERENCES waste_reports (id) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_schedule_staff FOREIGN KEY (staff_id) REFERENCES users (id) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
