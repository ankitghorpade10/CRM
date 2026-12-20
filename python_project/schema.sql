-- ==========================================================
-- WorkPulse: Corporate Work Tracking System
-- MySQL Relational Database Schema & Initial Seed Data
-- ==========================================================

CREATE DATABASE IF NOT EXISTS corporate_work_tracker
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE corporate_work_tracker;

-- 1. Users Table
DROP TABLE IF EXISTS activity_pings;
DROP TABLE IF EXISTS task_events;
DROP TABLE IF EXISTS tasks;
DROP TABLE IF EXISTS breaks;
DROP TABLE IF EXISTS attendance_sessions;
DROP TABLE IF EXISTS users;

CREATE TABLE users (
    id VARCHAR(36) PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    email VARCHAR(150) NOT NULL UNIQUE,
    role ENUM('employee', 'manager') NOT NULL DEFAULT 'employee',
    department VARCHAR(100) NOT NULL,
    title VARCHAR(100) NOT NULL,
    avatar VARCHAR(255) DEFAULT '',
    expected_start_time VARCHAR(10) DEFAULT '09:00',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- 2. Attendance Sessions Table
CREATE TABLE attendance_sessions (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL,
    login_time DATETIME NOT NULL,
    logout_time DATETIME NULL,
    is_late BOOLEAN DEFAULT FALSE,
    late_minutes INT DEFAULT 0,
    total_hours DECIMAL(5, 2) DEFAULT 0.00,
    productive_hours DECIMAL(5, 2) DEFAULT 0.00,
    break_minutes INT DEFAULT 0,
    idle_minutes INT DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    INDEX idx_user_session (user_id, login_time)
) ENGINE=InnoDB;

-- 3. Breaks Table
CREATE TABLE breaks (
    id VARCHAR(36) PRIMARY KEY,
    session_id VARCHAR(36) NOT NULL,
    break_type ENUM('Coffee Break', 'Lunch', 'Bio Break', 'Personal', 'Other') NOT NULL DEFAULT 'Coffee Break',
    start_time DATETIME NOT NULL,
    end_time DATETIME NULL,
    duration_minutes INT DEFAULT 0,
    FOREIGN KEY (session_id) REFERENCES attendance_sessions(id) ON DELETE CASCADE,
    INDEX idx_session_breaks (session_id)
) ENGINE=InnoDB;

-- 4. Tasks Table
CREATE TABLE tasks (
    id VARCHAR(36) PRIMARY KEY,
    title VARCHAR(255) NOT NULL,
    description TEXT,
    assigned_to VARCHAR(36) NOT NULL,
    priority ENUM('Low', 'Medium', 'High', 'Critical') NOT NULL DEFAULT 'Medium',
    status ENUM('To Do', 'In Progress', 'Blocked', 'Done') NOT NULL DEFAULT 'To Do',
    deadline DATETIME NOT NULL,
    progress INT NOT NULL DEFAULT 0,
    estimated_hours DECIMAL(5, 2) DEFAULT 4.00,
    actual_hours_spent DECIMAL(5, 2) DEFAULT 0.00,
    blocked_reason TEXT NULL,
    completed_at DATETIME NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (assigned_to) REFERENCES users(id) ON DELETE CASCADE,
    INDEX idx_assigned_status (assigned_to, status)
) ENGINE=InnoDB;

-- 5. Task Events Table (Audit Trail)
CREATE TABLE task_events (
    id VARCHAR(36) PRIMARY KEY,
    task_id VARCHAR(36) NOT NULL,
    user_id VARCHAR(36) NOT NULL,
    event ENUM('started', 'paused', 'blocked', 'resumed', 'done') NOT NULL,
    note TEXT NULL,
    timestamp DATETIME NOT NULL,
    FOREIGN KEY (task_id) REFERENCES tasks(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    INDEX idx_task_event (task_id, timestamp)
) ENGINE=InnoDB;

-- 6. Activity Pings Table (Heartbeat Engine)
CREATE TABLE activity_pings (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL,
    timestamp DATETIME NOT NULL,
    task_in_progress_id VARCHAR(36) NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    INDEX idx_user_ping (user_id, timestamp)
) ENGINE=InnoDB;

-- ==========================================================
-- SEED DATA
-- ==========================================================

INSERT INTO users (id, name, email, role, department, title, avatar, expected_start_time) VALUES
('usr-1', 'Sarah Jenkins', 'sarah.jenkins@acme.corp', 'manager', 'Engineering', 'VP of Engineering', 'https://images.unsplash.com/photo-1573496359142-b8d87734a5a2?w=150', '09:00'),
('usr-2', 'Priya Sharma', 'priya.sharma@acme.corp', 'employee', 'Core Platform', 'Senior Backend Engineer', 'https://images.unsplash.com/photo-1580489944761-15a19d654956?w=150', '09:00'),
('usr-3', 'Alex Rivera', 'alex.rivera@acme.corp', 'employee', 'Core Platform', 'Lead Frontend Developer', 'https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=150', '09:00'),
('usr-4', 'David Kim', 'david.kim@acme.corp', 'employee', 'DevOps & Infrastructure', 'Cloud DevOps Specialist', 'https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?w=150', '09:00'),
('usr-5', 'Elena Chen', 'elena.chen@acme.corp', 'employee', 'Quality Assurance', 'Senior QA Automation Engineer', 'https://images.unsplash.com/photo-1544005313-94ddf0286df2?w=150', '09:00'),
('usr-6', 'Marcus Vance', 'marcus.vance@acme.corp', 'employee', 'Product & Design', 'UI/UX Product Designer', 'https://images.unsplash.com/photo-1500648767791-00dcc994a43e?w=150', '09:30');

-- Active Sessions for Today
INSERT INTO attendance_sessions (id, user_id, login_time, is_late, late_minutes, total_hours, productive_hours, break_minutes) VALUES
('ses-1', 'usr-1', NOW() - INTERVAL 4 HOUR, FALSE, 0, 4.0, 3.5, 0),
('ses-2', 'usr-2', NOW() - INTERVAL 4 HOUR, FALSE, 0, 4.0, 3.5, 15),
('ses-3', 'usr-3', NOW() - INTERVAL 3 HOUR, TRUE, 25, 3.0, 2.0, 30),
('ses-4', 'usr-4', NOW() - INTERVAL 3 HOUR, TRUE, 5, 3.0, 1.5, 0),
('ses-5', 'usr-5', NOW() - INTERVAL 4 HOUR, FALSE, 0, 4.0, 4.0, 0);

-- Active Breaks
INSERT INTO breaks (id, session_id, break_type, start_time, end_time, duration_minutes) VALUES
('brk-1', 'ses-2', 'Coffee Break', NOW() - INTERVAL 2 HOUR, NOW() - INTERVAL 105 MINUTE, 15),
('brk-2', 'ses-3', 'Lunch', NOW() - INTERVAL 30 MINUTE, NULL, 0);

-- Initial Tasks
INSERT INTO tasks (id, title, description, assigned_to, priority, status, deadline, progress, estimated_hours, actual_hours_spent, blocked_reason) VALUES
('tsk-101', 'Migrate OAuth token service to Redis cluster', 'Ensure token renewal is resilient to regional failover with zero downtime during key rotation.', 'usr-2', 'Critical', 'In Progress', NOW() + INTERVAL 8 HOUR, 65, 6.0, 3.5, NULL),
('tsk-102', 'Design system tokens update for high contrast accessibility', 'Update CSS variables and accessible color contrasts across all input components.', 'usr-3', 'Medium', 'In Progress', NOW() + INTERVAL 7 HOUR, 40, 4.0, 2.0, NULL),
('tsk-103', 'Kubernetes ingress timeout resolution on staging gateway', 'Resolve 504 Gateway Timeout during batch export jobs by increasing proxy buffering limits.', 'usr-4', 'High', 'Blocked', NOW() + INTERVAL 4 HOUR, 25, 3.0, 1.5, 'Awaiting AWS IAM security group approval from corporate security ops.'),
('tsk-104', 'E2E Cypress test suite for multi-factor login flow', 'Automate biometric and TOTP verification test flows across Chrome and Safari.', 'usr-5', 'Medium', 'Done', NOW() + INTERVAL 24 HOUR, 100, 5.0, 4.2, NULL),
('tsk-105', 'Mobile app navigation overhaul wireframes', 'Create high-fidelity interactive Figma wireframes for the bottom navigation and quick-action drawer.', 'usr-6', 'Low', 'To Do', NOW() + INTERVAL 48 HOUR, 0, 8.0, 0.0, NULL);

-- Task Events
INSERT INTO task_events (id, task_id, user_id, event, note, timestamp) VALUES
('evt-1', 'tsk-104', 'usr-5', 'started', 'Started Cypress test setup and fixture mocking', NOW() - INTERVAL 3 HOUR),
('evt-2', 'tsk-101', 'usr-2', 'started', 'Initial scaffolding for Redis connection pooling', NOW() - INTERVAL 3 HOUR),
('evt-3', 'tsk-103', 'usr-4', 'blocked', 'Blocked: IAM role permissions denied for gateway cluster config', NOW() - INTERVAL 2 HOUR),
('evt-4', 'tsk-104', 'usr-5', 'done', 'All 18 test specs passing in CI/CD pipeline', NOW() - INTERVAL 1 HOUR);

-- Heartbeat Activity Pings
INSERT INTO activity_pings (user_id, timestamp, task_in_progress_id) VALUES
('usr-1', NOW() - INTERVAL 30 SECOND, NULL),
('usr-2', NOW() - INTERVAL 45 SECOND, 'tsk-101'),
('usr-3', NOW() - INTERVAL 80 SECOND, 'tsk-102'),
('usr-4', NOW() - INTERVAL 15 MINUTE, 'tsk-103'), -- 15 mins ago -> Idle!
('usr-5', NOW() - INTERVAL 20 SECOND, NULL);
