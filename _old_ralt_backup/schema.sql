-- =============================================================================
-- RaltHiring Production MySQL 8.0 Schema (utf8mb4)
-- =============================================================================
CREATE DATABASE IF NOT EXISTS ralthiring_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE ralthiring_db;

SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;

-- -----------------------------------------------------------------------------
-- 1. users
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    password VARCHAR(128) NOT NULL,
    last_login DATETIME(6) NULL,
    is_superuser TINYINT(1) NOT NULL DEFAULT 0,
    email VARCHAR(255) NOT NULL,
    full_name VARCHAR(50) NOT NULL DEFAULT '',
    first_name VARCHAR(50) NOT NULL DEFAULT '',
    last_name VARCHAR(50) NOT NULL DEFAULT '',
    mobile VARCHAR(15) NULL,
    phone VARCHAR(15) NOT NULL DEFAULT '',
    role VARCHAR(20) NOT NULL DEFAULT 'job_seeker',
    is_email_verified TINYINT(1) NOT NULL DEFAULT 0,
    is_mobile_verified TINYINT(1) NOT NULL DEFAULT 0,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    is_staff TINYINT(1) NOT NULL DEFAULT 0,
    failed_login_attempts SMALLINT UNSIGNED NOT NULL DEFAULT 0,
    locked_until DATETIME(6) NULL,
    last_login_ip VARCHAR(45) NULL,
    auth_provider VARCHAR(20) NOT NULL DEFAULT 'email',
    google_sub VARCHAR(255) NOT NULL DEFAULT '',
    is_deleted TINYINT(1) NOT NULL DEFAULT 0,
    deleted_at DATETIME(6) NULL,
    created_at DATETIME(6) NOT NULL,
    updated_at DATETIME(6) NOT NULL,
    UNIQUE KEY uq_users_email (email),
    UNIQUE KEY uq_users_mobile (mobile),
    INDEX idx_users_role_active (role, is_active),
    INDEX idx_users_is_email_verified (is_email_verified),
    INDEX idx_users_is_deleted (is_deleted)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------------------------
-- 2. verification_tokens
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS verification_tokens (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    user_id BIGINT NOT NULL,
    token_hash VARCHAR(64) NOT NULL,
    otp_hash VARCHAR(64) NOT NULL DEFAULT '',
    purpose VARCHAR(30) NOT NULL,
    expires_at DATETIME(6) NOT NULL,
    used_at DATETIME(6) NULL,
    created_at DATETIME(6) NOT NULL,
    updated_at DATETIME(6) NOT NULL,
    UNIQUE KEY uq_verification_token_hash (token_hash),
    INDEX idx_vt_purpose_expires (purpose, expires_at),
    CONSTRAINT fk_vt_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------------------------
-- 3. audit_logs
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS audit_logs (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    actor_id BIGINT NULL,
    action VARCHAR(80) NOT NULL,
    target_type VARCHAR(60) NOT NULL DEFAULT '',
    target_id VARCHAR(64) NOT NULL DEFAULT '',
    ip_address VARCHAR(45) NULL,
    user_agent VARCHAR(500) NOT NULL DEFAULT '',
    metadata JSON NOT NULL,
    created_at DATETIME(6) NOT NULL,
    INDEX idx_audit_action_created (action, created_at DESC),
    INDEX idx_audit_target (target_type, target_id),
    CONSTRAINT fk_audit_actor FOREIGN KEY (actor_id) REFERENCES users (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------------------------
-- 4. companies
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS companies (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(150) NOT NULL,
    slug VARCHAR(190) NOT NULL,
    industry VARCHAR(100) NOT NULL,
    company_size VARCHAR(40) NOT NULL DEFAULT '50-200',
    headquarters VARCHAR(120) NOT NULL,
    website VARCHAR(255) NOT NULL DEFAULT '',
    logo_url VARCHAR(500) NOT NULL DEFAULT '',
    description LONGTEXT NOT NULL,
    founded_year SMALLINT UNSIGNED NULL,
    approval_status VARCHAR(20) NOT NULL DEFAULT 'approved',
    is_verified TINYINT(1) NOT NULL DEFAULT 0,
    is_deleted TINYINT(1) NOT NULL DEFAULT 0,
    deleted_at DATETIME(6) NULL,
    created_at DATETIME(6) NOT NULL,
    updated_at DATETIME(6) NOT NULL,
    UNIQUE KEY uq_companies_name (name),
    UNIQUE KEY uq_companies_slug (slug),
    INDEX idx_company_status_ind (approval_status, industry),
    INDEX idx_company_hq (headquarters)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------------------------
-- 5. employer_profiles
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS employer_profiles (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    user_id BIGINT NOT NULL,
    company_id BIGINT NOT NULL,
    designation VARCHAR(100) NOT NULL,
    department VARCHAR(100) NOT NULL DEFAULT '',
    is_primary_contact TINYINT(1) NOT NULL DEFAULT 1,
    created_at DATETIME(6) NOT NULL,
    updated_at DATETIME(6) NOT NULL,
    UNIQUE KEY uq_employer_user (user_id),
    CONSTRAINT fk_emp_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
    CONSTRAINT fk_emp_company FOREIGN KEY (company_id) REFERENCES companies (id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------------------------
-- 6. company_reviews
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS company_reviews (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    company_id BIGINT NOT NULL,
    reviewer_id BIGINT NOT NULL,
    rating SMALLINT UNSIGNED NOT NULL,
    title VARCHAR(150) NOT NULL,
    pros LONGTEXT NOT NULL,
    cons LONGTEXT NOT NULL,
    job_title VARCHAR(100) NOT NULL DEFAULT '',
    employment_status VARCHAR(20) NOT NULL DEFAULT 'current',
    is_anonymous TINYINT(1) NOT NULL DEFAULT 0,
    is_approved TINYINT(1) NOT NULL DEFAULT 1,
    is_deleted TINYINT(1) NOT NULL DEFAULT 0,
    deleted_at DATETIME(6) NULL,
    created_at DATETIME(6) NOT NULL,
    updated_at DATETIME(6) NOT NULL,
    UNIQUE KEY uq_company_review_user (company_id, reviewer_id),
    CONSTRAINT chk_review_rating CHECK (rating BETWEEN 1 AND 5),
    CONSTRAINT fk_rev_company FOREIGN KEY (company_id) REFERENCES companies (id) ON DELETE CASCADE,
    CONSTRAINT fk_rev_reviewer FOREIGN KEY (reviewer_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------------------------
-- 7. job_categories & 8. skills
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS job_categories (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    slug VARCHAR(120) NOT NULL,
    icon VARCHAR(60) NOT NULL DEFAULT 'bi-briefcase-fill',
    description LONGTEXT NOT NULL,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    created_at DATETIME(6) NOT NULL,
    updated_at DATETIME(6) NOT NULL,
    UNIQUE KEY uq_cat_name (name),
    UNIQUE KEY uq_cat_slug (slug),
    INDEX idx_cat_active (is_active)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS skills (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(80) NOT NULL,
    slug VARCHAR(100) NOT NULL,
    created_at DATETIME(6) NOT NULL,
    updated_at DATETIME(6) NOT NULL,
    UNIQUE KEY uq_skill_name (name),
    UNIQUE KEY uq_skill_slug (slug)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------------------------
-- 9. jobs & 10. job_skills
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS jobs (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    title VARCHAR(150) NOT NULL,
    slug VARCHAR(190) NOT NULL,
    description LONGTEXT NOT NULL,
    responsibilities LONGTEXT NOT NULL,
    qualifications LONGTEXT NOT NULL,
    company_id BIGINT NOT NULL,
    posted_by_id BIGINT NOT NULL,
    category_id BIGINT NOT NULL,
    department VARCHAR(100) NOT NULL DEFAULT '',
    education_requirement VARCHAR(100) NOT NULL DEFAULT '',
    location VARCHAR(120) NOT NULL,
    job_type VARCHAR(20) NOT NULL DEFAULT 'full-time',
    work_mode VARCHAR(20) NOT NULL DEFAULT 'on-site',
    experience_min SMALLINT UNSIGNED NOT NULL DEFAULT 0,
    experience_max SMALLINT UNSIGNED NOT NULL DEFAULT 0,
    salary_min DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
    salary_max DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
    currency VARCHAR(10) NOT NULL DEFAULT 'INR',
    openings SMALLINT UNSIGNED NOT NULL DEFAULT 1,
    status VARCHAR(20) NOT NULL DEFAULT 'active',
    is_featured TINYINT(1) NOT NULL DEFAULT 0,
    is_approved TINYINT(1) NOT NULL DEFAULT 1,
    views_count INT UNSIGNED NOT NULL DEFAULT 0,
    applications_count INT UNSIGNED NOT NULL DEFAULT 0,
    posted_at DATETIME(6) NOT NULL,
    expires_at DATETIME(6) NOT NULL,
    is_deleted TINYINT(1) NOT NULL DEFAULT 0,
    deleted_at DATETIME(6) NULL,
    created_at DATETIME(6) NOT NULL,
    updated_at DATETIME(6) NOT NULL,
    UNIQUE KEY uq_jobs_slug (slug),
    INDEX idx_jobs_status_posted_at (status, posted_at),
    INDEX idx_jobs_active_posted (status, is_approved, posted_at DESC),
    INDEX idx_jobs_cat_status_loc (category_id, status, location),
    INDEX idx_jobs_company_status (company_id, status),
    INDEX idx_jobs_featured_posted (is_featured, status, posted_at DESC),
    INDEX idx_jobs_exp_range (experience_min, experience_max),
    INDEX idx_jobs_sal_range (salary_min, salary_max),
    INDEX idx_jobs_type_mode_status (job_type, work_mode, status),
    INDEX idx_jobs_expires_at (expires_at),
    FULLTEXT INDEX idx_jobs_fulltext (title, description),
    CONSTRAINT chk_jobs_exp CHECK (experience_max >= experience_min),
    CONSTRAINT chk_jobs_sal CHECK (salary_max >= salary_min),
    CONSTRAINT chk_jobs_openings CHECK (openings >= 1),
    CONSTRAINT fk_jobs_company FOREIGN KEY (company_id) REFERENCES companies (id) ON DELETE CASCADE,
    CONSTRAINT fk_jobs_posted_by FOREIGN KEY (posted_by_id) REFERENCES users (id) ON DELETE RESTRICT,
    CONSTRAINT fk_jobs_category FOREIGN KEY (category_id) REFERENCES job_categories (id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS job_skills (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    job_id BIGINT NOT NULL,
    skill_id BIGINT NOT NULL,
    is_required TINYINT(1) NOT NULL DEFAULT 1,
    UNIQUE KEY uq_job_skill (job_id, skill_id),
    CONSTRAINT fk_js_job FOREIGN KEY (job_id) REFERENCES jobs (id) ON DELETE CASCADE,
    CONSTRAINT fk_js_skill FOREIGN KEY (skill_id) REFERENCES skills (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------------------------
-- 11. job_seeker_profiles, 12. education, 13. work_experience, 14. resumes
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS job_seeker_profiles (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    user_id BIGINT NOT NULL,
    headline VARCHAR(200) NOT NULL DEFAULT '',
    summary LONGTEXT NOT NULL,
    location VARCHAR(120) NOT NULL DEFAULT '',
    current_city VARCHAR(120) NOT NULL DEFAULT '',
    state VARCHAR(100) NOT NULL DEFAULT '',
    photo VARCHAR(100) NULL,
    experience_level VARCHAR(20) NOT NULL DEFAULT 'fresher',
    total_experience_years DECIMAL(4, 1) NOT NULL DEFAULT 0.0,
    current_salary_lpa DECIMAL(6, 2) NULL,
    expected_salary_lpa DECIMAL(6, 2) NULL,
    notice_period VARCHAR(20) NOT NULL DEFAULT '30_days',
    job_type_preference VARCHAR(20) NOT NULL DEFAULT '',
    preferred_roles VARCHAR(255) NOT NULL DEFAULT '',
    preferred_locations VARCHAR(255) NOT NULL DEFAULT '',
    linkedin_url VARCHAR(255) NOT NULL DEFAULT '',
    github_url VARCHAR(255) NOT NULL DEFAULT '',
    portfolio_url VARCHAR(255) NOT NULL DEFAULT '',
    is_open_to_work TINYINT(1) NOT NULL DEFAULT 1,
    profile_completion SMALLINT UNSIGNED NOT NULL DEFAULT 0,
    created_at DATETIME(6) NOT NULL,
    updated_at DATETIME(6) NOT NULL,
    UNIQUE KEY uq_seeker_user (user_id),
    INDEX idx_seeker_location (location),
    CONSTRAINT fk_seeker_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS job_seeker_profiles_skills (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    jobseekerprofile_id BIGINT NOT NULL,
    skill_id BIGINT NOT NULL,
    UNIQUE KEY uq_seeker_skill (jobseekerprofile_id, skill_id),
    CONSTRAINT fk_ss_profile FOREIGN KEY (jobseekerprofile_id) REFERENCES job_seeker_profiles (id) ON DELETE CASCADE,
    CONSTRAINT fk_ss_skill FOREIGN KEY (skill_id) REFERENCES skills (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS education (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    profile_id BIGINT NOT NULL,
    degree VARCHAR(120) NOT NULL,
    field_of_study VARCHAR(120) NOT NULL DEFAULT '',
    institution VARCHAR(180) NOT NULL,
    start_year SMALLINT UNSIGNED NOT NULL,
    end_year SMALLINT UNSIGNED NULL,
    is_current TINYINT(1) NOT NULL DEFAULT 0,
    grade VARCHAR(40) NOT NULL DEFAULT '',
    created_at DATETIME(6) NOT NULL,
    updated_at DATETIME(6) NOT NULL,
    CONSTRAINT fk_edu_profile FOREIGN KEY (profile_id) REFERENCES job_seeker_profiles (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS work_experience (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    profile_id BIGINT NOT NULL,
    job_title VARCHAR(150) NOT NULL,
    company_name VARCHAR(150) NOT NULL,
    location VARCHAR(120) NOT NULL DEFAULT '',
    start_date DATE NOT NULL,
    end_date DATE NULL,
    is_current TINYINT(1) NOT NULL DEFAULT 0,
    description LONGTEXT NOT NULL,
    created_at DATETIME(6) NOT NULL,
    updated_at DATETIME(6) NOT NULL,
    CONSTRAINT fk_exp_profile FOREIGN KEY (profile_id) REFERENCES job_seeker_profiles (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS resumes (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    profile_id BIGINT NOT NULL,
    title VARCHAR(150) NOT NULL,
    file VARCHAR(255) NOT NULL,
    original_filename VARCHAR(255) NOT NULL,
    file_size INT UNSIGNED NOT NULL,
    mime_type VARCHAR(120) NOT NULL,
    is_primary TINYINT(1) NOT NULL DEFAULT 0,
    is_deleted TINYINT(1) NOT NULL DEFAULT 0,
    deleted_at DATETIME(6) NULL,
    created_at DATETIME(6) NOT NULL,
    updated_at DATETIME(6) NOT NULL,
    INDEX idx_resumes_primary (profile_id, is_primary),
    CONSTRAINT fk_resume_profile FOREIGN KEY (profile_id) REFERENCES job_seeker_profiles (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------------------------
-- 15. applications & 16. application_status_history
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS applications (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    job_id BIGINT NOT NULL,
    applicant_id BIGINT NOT NULL,
    resume_id BIGINT NULL,
    cover_note LONGTEXT NOT NULL,
    current_location VARCHAR(120) NOT NULL DEFAULT '',
    notice_period VARCHAR(30) NOT NULL DEFAULT '',
    expected_salary_lpa DECIMAL(6, 2) NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'applied',
    employer_notes LONGTEXT NOT NULL,
    applied_at DATETIME(6) NOT NULL,
    is_deleted TINYINT(1) NOT NULL DEFAULT 0,
    deleted_at DATETIME(6) NULL,
    created_at DATETIME(6) NOT NULL,
    updated_at DATETIME(6) NOT NULL,
    UNIQUE KEY uq_application_job_applicant (job_id, applicant_id),
    INDEX idx_app_applicant_date (applicant_id, applied_at DESC),
    INDEX idx_app_job_status (job_id, status),
    CONSTRAINT fk_app_job FOREIGN KEY (job_id) REFERENCES jobs (id) ON DELETE CASCADE,
    CONSTRAINT fk_app_applicant FOREIGN KEY (applicant_id) REFERENCES users (id) ON DELETE CASCADE,
    CONSTRAINT fk_app_resume FOREIGN KEY (resume_id) REFERENCES resumes (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS application_status_history (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    application_id BIGINT NOT NULL,
    from_status VARCHAR(20) NOT NULL DEFAULT '',
    to_status VARCHAR(20) NOT NULL,
    changed_by_id BIGINT NULL,
    note LONGTEXT NOT NULL,
    changed_at DATETIME(6) NOT NULL,
    INDEX idx_ash_app_date (application_id, changed_at DESC),
    CONSTRAINT fk_ash_app FOREIGN KEY (application_id) REFERENCES applications (id) ON DELETE CASCADE,
    CONSTRAINT fk_ash_user FOREIGN KEY (changed_by_id) REFERENCES users (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------------------------
-- 17. saved_jobs, 18. search_history, 19. job_alerts, 20. notifications
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS saved_jobs (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    user_id BIGINT NOT NULL,
    job_id BIGINT NOT NULL,
    saved_at DATETIME(6) NOT NULL,
    UNIQUE KEY uq_saved_job_user (user_id, job_id),
    CONSTRAINT fk_saved_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
    CONSTRAINT fk_saved_job FOREIGN KEY (job_id) REFERENCES jobs (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS search_history (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    user_id BIGINT NULL,
    keyword VARCHAR(150) NOT NULL,
    location VARCHAR(120) NOT NULL DEFAULT '',
    filters JSON NOT NULL,
    results_count INT UNSIGNED NOT NULL DEFAULT 0,
    searched_at DATETIME(6) NOT NULL,
    INDEX idx_search_kw_date (keyword, searched_at DESC),
    CONSTRAINT fk_search_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS job_alerts (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    user_id BIGINT NOT NULL,
    name VARCHAR(120) NOT NULL,
    keyword VARCHAR(150) NOT NULL DEFAULT '',
    location VARCHAR(120) NOT NULL DEFAULT '',
    category_id BIGINT NULL,
    job_type VARCHAR(20) NOT NULL DEFAULT '',
    experience_min SMALLINT UNSIGNED NULL,
    salary_min DECIMAL(10, 2) NULL,
    frequency VARCHAR(20) NOT NULL DEFAULT 'daily',
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    last_sent_at DATETIME(6) NULL,
    is_deleted TINYINT(1) NOT NULL DEFAULT 0,
    deleted_at DATETIME(6) NULL,
    created_at DATETIME(6) NOT NULL,
    updated_at DATETIME(6) NOT NULL,
    INDEX idx_alert_freq_active (frequency, is_active),
    CONSTRAINT fk_alert_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
    CONSTRAINT fk_alert_cat FOREIGN KEY (category_id) REFERENCES job_categories (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS notifications (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    recipient_id BIGINT NOT NULL,
    notification_type VARCHAR(40) NOT NULL DEFAULT 'system',
    title VARCHAR(200) NOT NULL,
    message LONGTEXT NOT NULL,
    action_url VARCHAR(255) NOT NULL DEFAULT '',
    metadata JSON NOT NULL,
    is_read TINYINT(1) NOT NULL DEFAULT 0,
    read_at DATETIME(6) NULL,
    created_at DATETIME(6) NOT NULL,
    INDEX idx_notif_user_read_date (recipient_id, is_read, created_at DESC),
    CONSTRAINT fk_notif_user FOREIGN KEY (recipient_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

SET FOREIGN_KEY_CHECKS = 1;
