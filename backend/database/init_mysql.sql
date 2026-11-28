-- =========================================================================
-- AI-POWERED VALET TRANSPARENCY AND VEHICLE SECURITY PLATFORM
-- Database Creation & Schema Definition Script for MySQL
-- Database: ai_valet_db
-- =========================================================================

CREATE DATABASE IF NOT EXISTS ai_valet_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE ai_valet_db;

-- 1. USERS TABLE
CREATE TABLE IF NOT EXISTS users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    email VARCHAR(191) NOT NULL UNIQUE,
    hashed_password VARCHAR(255) NOT NULL,
    full_name VARCHAR(150) NOT NULL,
    phone VARCHAR(30) NULL,
    role VARCHAR(30) NOT NULL DEFAULT 'customer',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_user_email (email),
    INDEX idx_user_role (role)
) ENGINE=InnoDB;

-- 2. VEHICLES TABLE
CREATE TABLE IF NOT EXISTS vehicles (
    id INT AUTO_INCREMENT PRIMARY KEY,
    customer_id INT NOT NULL,
    license_plate VARCHAR(50) NOT NULL UNIQUE,
    make VARCHAR(50) NOT NULL,
    model VARCHAR(50) NOT NULL,
    year INT NULL,
    color VARCHAR(30) NOT NULL,
    vehicle_type VARCHAR(30) NOT NULL DEFAULT 'Sedan',
    notes TEXT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (customer_id) REFERENCES users(id) ON DELETE CASCADE,
    INDEX idx_vehicle_plate (license_plate),
    INDEX idx_vehicle_customer (customer_id)
) ENGINE=InnoDB;

-- 3. VALET STAFF TABLE
CREATE TABLE IF NOT EXISTS valet_staff (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL UNIQUE,
    employee_code VARCHAR(50) NOT NULL UNIQUE,
    phone_number VARCHAR(30) NULL,
    shift_status VARCHAR(30) NOT NULL DEFAULT 'active',
    total_retrievals INT NOT NULL DEFAULT 0,
    rating FLOAT NOT NULL DEFAULT 4.9,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    INDEX idx_staff_code (employee_code)
) ENGINE=InnoDB;

-- 4. PARKING SLOTS TABLE
CREATE TABLE IF NOT EXISTS parking_slots (
    id INT AUTO_INCREMENT PRIMARY KEY,
    slot_number VARCHAR(30) NOT NULL UNIQUE,
    section VARCHAR(30) NOT NULL DEFAULT 'A',
    floor_level VARCHAR(30) NOT NULL DEFAULT 'Ground',
    slot_type VARCHAR(30) NOT NULL DEFAULT 'Standard',
    status VARCHAR(30) NOT NULL DEFAULT 'available',
    distance_meters FLOAT NOT NULL DEFAULT 50.0,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_slot_status (status)
) ENGINE=InnoDB;

-- 5. VALET TICKETS TABLE
CREATE TABLE IF NOT EXISTS valet_tickets (
    id INT AUTO_INCREMENT PRIMARY KEY,
    ticket_uuid VARCHAR(64) NOT NULL UNIQUE,
    customer_id INT NOT NULL,
    vehicle_id INT NOT NULL,
    staff_id INT NULL,
    slot_id INT NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'requested',
    check_in_time DATETIME NULL,
    parked_time DATETIME NULL,
    retrieval_requested_time DATETIME NULL,
    check_out_time DATETIME NULL,
    qr_code_token VARCHAR(128) NULL UNIQUE,
    pin_code VARCHAR(10) DEFAULT '1234',
    estimated_wait_time_mins FLOAT DEFAULT 8.0,
    fee FLOAT DEFAULT 25.0,
    payment_status VARCHAR(20) DEFAULT 'unpaid',
    notes TEXT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (customer_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (vehicle_id) REFERENCES vehicles(id) ON DELETE CASCADE,
    FOREIGN KEY (staff_id) REFERENCES valet_staff(id) ON DELETE SET NULL,
    FOREIGN KEY (slot_id) REFERENCES parking_slots(id) ON DELETE SET NULL,
    INDEX idx_ticket_status (status),
    INDEX idx_ticket_uuid (ticket_uuid)
) ENGINE=InnoDB;

-- 6. VEHICLE IMAGES TABLE
CREATE TABLE IF NOT EXISTS vehicle_images (
    id INT AUTO_INCREMENT PRIMARY KEY,
    ticket_id INT NOT NULL,
    phase VARCHAR(20) NOT NULL DEFAULT 'check_in',
    angle VARCHAR(20) NOT NULL DEFAULT 'front',
    file_path VARCHAR(255) NOT NULL,
    uploaded_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (ticket_id) REFERENCES valet_tickets(id) ON DELETE CASCADE,
    INDEX idx_image_ticket (ticket_id)
) ENGINE=InnoDB;

-- 7. DAMAGE REPORTS TABLE
CREATE TABLE IF NOT EXISTS damage_reports (
    id INT AUTO_INCREMENT PRIMARY KEY,
    ticket_id INT NOT NULL,
    image_id INT NULL,
    phase VARCHAR(20) NOT NULL DEFAULT 'check_in',
    angle VARCHAR(20) DEFAULT 'front',
    damage_type VARCHAR(40) NOT NULL DEFAULT 'scratch',
    severity VARCHAR(20) NOT NULL DEFAULT 'minor',
    confidence_score FLOAT NOT NULL DEFAULT 0.85,
    bounding_box TEXT NULL,
    is_new_damage BOOLEAN NOT NULL DEFAULT FALSE,
    detection_method VARCHAR(50) DEFAULT 'YOLOv8_CV_Hybrid',
    annotated_image_path VARCHAR(255) NULL,
    comparison_summary TEXT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (ticket_id) REFERENCES valet_tickets(id) ON DELETE CASCADE,
    FOREIGN KEY (image_id) REFERENCES vehicle_images(id) ON DELETE SET NULL,
    INDEX idx_damage_ticket (ticket_id)
) ENGINE=InnoDB;

-- 8. GPS TRACKING TABLE
CREATE TABLE IF NOT EXISTS gps_tracking (
    id INT AUTO_INCREMENT PRIMARY KEY,
    ticket_id INT NOT NULL,
    vehicle_id INT NOT NULL,
    latitude FLOAT NOT NULL,
    longitude FLOAT NOT NULL,
    speed_kmh FLOAT NOT NULL DEFAULT 0.0,
    heading FLOAT NOT NULL DEFAULT 0.0,
    is_in_geofence BOOLEAN NOT NULL DEFAULT TRUE,
    is_simulated BOOLEAN NOT NULL DEFAULT TRUE,
    recorded_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (ticket_id) REFERENCES valet_tickets(id) ON DELETE CASCADE,
    FOREIGN KEY (vehicle_id) REFERENCES vehicles(id) ON DELETE CASCADE,
    INDEX idx_gps_ticket (ticket_id),
    INDEX idx_gps_time (recorded_at)
) ENGINE=InnoDB;

-- 9. SECURITY ALERTS TABLE
CREATE TABLE IF NOT EXISTS security_alerts (
    id INT AUTO_INCREMENT PRIMARY KEY,
    ticket_id INT NULL,
    vehicle_id INT NULL,
    alert_type VARCHAR(50) NOT NULL,
    severity VARCHAR(20) NOT NULL DEFAULT 'medium',
    title VARCHAR(150) NOT NULL,
    description TEXT NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'active',
    resolved_by VARCHAR(100) NULL,
    resolved_at DATETIME NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (ticket_id) REFERENCES valet_tickets(id) ON DELETE CASCADE,
    FOREIGN KEY (vehicle_id) REFERENCES vehicles(id) ON DELETE CASCADE,
    INDEX idx_alert_status (status)
) ENGINE=InnoDB;

-- 10. RETRIEVAL REQUESTS TABLE
CREATE TABLE IF NOT EXISTS retrieval_requests (
    id INT AUTO_INCREMENT PRIMARY KEY,
    ticket_id INT NOT NULL UNIQUE,
    customer_id INT NOT NULL,
    assigned_staff_id INT NULL,
    requested_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    estimated_retrieval_mins FLOAT NOT NULL DEFAULT 6.5,
    actual_retrieval_mins FLOAT NULL,
    priority_score FLOAT NOT NULL DEFAULT 1.0,
    priority_level VARCHAR(20) NOT NULL DEFAULT 'Normal',
    status VARCHAR(30) NOT NULL DEFAULT 'queued',
    customer_notes TEXT NULL,
    FOREIGN KEY (ticket_id) REFERENCES valet_tickets(id) ON DELETE CASCADE,
    FOREIGN KEY (customer_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (assigned_staff_id) REFERENCES valet_staff(id) ON DELETE SET NULL,
    INDEX idx_retrieval_status (status)
) ENGINE=InnoDB;

-- 11. PREDICTION RESULTS TABLE
CREATE TABLE IF NOT EXISTS prediction_results (
    id INT AUTO_INCREMENT PRIMARY KEY,
    ticket_id INT NOT NULL,
    predicted_duration_minutes FLOAT NOT NULL,
    baseline_duration_minutes FLOAT NOT NULL,
    mae_margin FLOAT DEFAULT 1.2,
    confidence_score FLOAT DEFAULT 0.92,
    priority_recommendation VARCHAR(30) DEFAULT 'Normal',
    model_version VARCHAR(50) DEFAULT 'RandomForestRegressor_v1.0',
    features_snapshot TEXT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (ticket_id) REFERENCES valet_tickets(id) ON DELETE CASCADE,
    INDEX idx_pred_ticket (ticket_id)
) ENGINE=InnoDB;

-- 12. ACTIVITY LOGS TABLE
CREATE TABLE IF NOT EXISTS activity_logs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NULL,
    action VARCHAR(100) NOT NULL,
    entity_type VARCHAR(50) NULL,
    entity_id INT NULL,
    details TEXT NULL,
    ip_address VARCHAR(50) NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL,
    INDEX idx_log_time (created_at)
) ENGINE=InnoDB;
