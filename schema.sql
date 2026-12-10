-- ============================================================================
-- College Event Registration System - MySQL Schema & Seed Data
-- ============================================================================

CREATE DATABASE IF NOT EXISTS college_events
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

USE college_events;

-- ----------------------------------------------------------------------------
-- Users Table (Students & Administrators)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    full_name VARCHAR(120) NOT NULL,
    email VARCHAR(150) NOT NULL UNIQUE,
    student_id VARCHAR(50) NULL UNIQUE,
    department VARCHAR(100) NULL,
    year_of_study VARCHAR(20) NULL,
    phone VARCHAR(20) NULL,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('student', 'admin') NOT NULL DEFAULT 'student',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_users_role (role)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- Events Table
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS events (
    id INT AUTO_INCREMENT PRIMARY KEY,
    title VARCHAR(180) NOT NULL,
    description TEXT NOT NULL,
    category ENUM(
        'Technical',
        'Cultural',
        'Sports',
        'Workshop',
        'Seminar',
        'Hackathon',
        'Other'
    ) NOT NULL DEFAULT 'Technical',
    event_date DATE NOT NULL,
    start_time TIME NOT NULL,
    end_time TIME NOT NULL,
    venue VARCHAR(180) NOT NULL,
    organizer VARCHAR(150) NOT NULL,
    max_capacity INT NOT NULL DEFAULT 100,
    registration_deadline DATETIME NULL,
    status ENUM('upcoming', 'ongoing', 'completed', 'cancelled') NOT NULL DEFAULT 'upcoming',
    is_featured BOOLEAN NOT NULL DEFAULT FALSE,
    created_by INT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_events_created_by
        FOREIGN KEY (created_by) REFERENCES users(id)
        ON DELETE SET NULL,
    CONSTRAINT chk_events_capacity CHECK (max_capacity > 0),
    INDEX idx_events_date (event_date),
    INDEX idx_events_category (category),
    INDEX idx_events_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- Registrations Table
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS registrations (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    event_id INT NOT NULL,
    status ENUM('confirmed', 'waitlisted', 'cancelled') NOT NULL DEFAULT 'confirmed',
    notes VARCHAR(255) NULL,
    registered_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_user_event (user_id, event_id),
    CONSTRAINT fk_reg_user
        FOREIGN KEY (user_id) REFERENCES users(id)
        ON DELETE CASCADE,
    CONSTRAINT fk_reg_event
        FOREIGN KEY (event_id) REFERENCES events(id)
        ON DELETE CASCADE,
    INDEX idx_reg_event_status (event_id, status),
    INDEX idx_reg_user_status (user_id, status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ============================================================================
-- Seed Data
-- Demo Credentials:
--   Admin:   admin@college.edu       / Admin@123
--   Student: aarav.sharma@college.edu / Student@123
--   Student: priya.patel@college.edu  / Student@123
-- ============================================================================

INSERT INTO users (full_name, email, student_id, department, year_of_study, phone, password_hash, role)
VALUES
    (
        'Dr. Ananya Rao (Campus Admin)',
        'admin@college.edu',
        NULL,
        'Student Affairs',
        NULL,
        '+91 98765 00001',
        'pbkdf2:sha256:600000$VHIpa2paCeInKs6e$353395ca68a1fc56b353bab1740a23be0519346b9e0953483eb294d11b22f544',
        'admin'
    ),
    (
        'Aarav Sharma',
        'aarav.sharma@college.edu',
        'CS2024001',
        'Computer Science',
        '3rd Year',
        '+91 98765 11101',
        'pbkdf2:sha256:600000$_o0BZtxIZFguB4Sk$f5f159134ebc015ea47eaa9abb8dd0615ab3fa502a2739b74340975d0044110c',
        'student'
    ),
    (
        'Priya Patel',
        'priya.patel@college.edu',
        'EC2024014',
        'Electronics & Comm.',
        '2nd Year',
        '+91 98765 11102',
        'pbkdf2:sha256:600000$MN90TqCWw7cmXqYN$5d661f6a8c1d0869ac1e48ac1b4dad853b68a3bd4f9925249c3ed0de7639d7e7',
        'student'
    )
ON DUPLICATE KEY UPDATE email = VALUES(email);

INSERT INTO events (
    title, description, category, event_date, start_time, end_time,
    venue, organizer, max_capacity, registration_deadline, status, is_featured, created_by
)
VALUES
    (
        'CampusCode 24-Hour Hackathon',
        'Collaborate in teams of up to 4 to build innovative software solutions around sustainability, smart campuses, and EdTech. Mentorship from industry engineers, meals, and exciting cash prizes included.',
        'Hackathon',
        '2027-01-22',
        '09:00:00',
        '21:00:00',
        'Innovation Center, Block A',
        'ACM Student Chapter',
        120,
        '2027-01-20 23:59:00',
        'upcoming',
        TRUE,
        1
    ),
    (
        'Full-Stack Web Engineering Workshop',
        'Hands-on bootcamp covering REST APIs with Flask, relational database modeling in MySQL, authentication security, and responsive frontend deployment. Bring your laptop with Python installed.',
        'Workshop',
        '2027-01-29',
        '14:00:00',
        '17:30:00',
        'CS Lab 302, Tech Building',
        'Developer Student Club',
        60,
        '2027-01-28 18:00:00',
        'upcoming',
        TRUE,
        1
    ),
    (
        'Annual Cultural Fiesta: Resonance 2027',
        'A vibrant evening celebrating music, contemporary dance, street theater, and fine arts performed by student clubs across departments. Open to all students and faculty.',
        'Cultural',
        '2027-02-06',
        '17:00:00',
        '22:00:00',
        'Main Open-Air Amphitheater',
        'Cultural Council',
        400,
        '2027-02-05 20:00:00',
        'upcoming',
        TRUE,
        1
    ),
    (
        'AI & Systems Research Symposium',
        'Keynote talks and panel discussions by alumni researchers and faculty on applied machine learning, distributed systems, and career pathways in research and engineering.',
        'Seminar',
        '2027-02-14',
        '10:30:00',
        '13:30:00',
        'Sir C.V. Raman Auditorium',
        'Department of Computer Science',
        200,
        '2027-02-13 17:00:00',
        'upcoming',
        FALSE,
        1
    ),
    (
        'Inter-Departmental Robotics & IoT Expo',
        'Showcase of autonomous rovers, smart-grid prototypes, and drone navigation demos built by engineering student teams. Includes live obstacle course trials.',
        'Technical',
        '2027-02-24',
        '10:00:00',
        '16:00:00',
        'Mechanical Engineering Atrium',
        'Robotics & Automation Society',
        150,
        '2027-02-22 23:59:00',
        'upcoming',
        FALSE,
        1
    ),
    (
        'Spring Varsity Badminton & Table Tennis Cup',
        'Knockout and league matches for singles and mixed doubles categories. Official fixtures will be emailed to confirmed participants 48 hours before kickoff.',
        'Sports',
        '2027-03-05',
        '08:30:00',
        '18:00:00',
        'Indoor Sports Complex',
        'Athletics & Sports Board',
        80,
        '2027-03-03 18:00:00',
        'upcoming',
        FALSE,
        1
    );

INSERT INTO registrations (user_id, event_id, status, notes)
VALUES
    (2, 1, 'confirmed', 'Team: Binary Builders'),
    (2, 2, 'confirmed', 'Bringing Linux laptop'),
    (3, 1, 'confirmed', 'UI/UX & Backend'),
    (3, 3, 'confirmed', 'Attending solo performance segment')
ON DUPLICATE KEY UPDATE status = VALUES(status);
