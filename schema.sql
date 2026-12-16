-- SlotSafe schema (MySQL 8.4, InnoDB)
-- Core idea: one row per slot is the source of truth. All state changes
-- happen inside a transaction that first locks that row with SELECT ... FOR UPDATE.

CREATE TABLE users (
  id            BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  email         VARCHAR(255) NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  role          ENUM('student','admin') NOT NULL DEFAULT 'student',
  created_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_users_email (email)
) ENGINE=InnoDB;

CREATE TABLE resources (
  id          BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  name        VARCHAR(120) NOT NULL,
  description VARCHAR(500) NULL,
  created_by  BIGINT UNSIGNED NOT NULL,
  created_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_resources_user FOREIGN KEY (created_by) REFERENCES users(id)
) ENGINE=InnoDB;

CREATE TABLE slots (
  id              BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  resource_id     BIGINT UNSIGNED NOT NULL,
  starts_at       DATETIME NOT NULL,
  ends_at         DATETIME NOT NULL,
  status          ENUM('free','held','booked') NOT NULL DEFAULT 'free',
  held_by         BIGINT UNSIGNED NULL,
  hold_expires_at DATETIME NULL,
  booked_by       BIGINT UNSIGNED NULL,
  UNIQUE KEY uq_slot_time (resource_id, starts_at),
  KEY idx_slot_expiry (status, hold_expires_at),
  CONSTRAINT fk_slots_resource FOREIGN KEY (resource_id) REFERENCES resources(id),
  CONSTRAINT fk_slots_held_by  FOREIGN KEY (held_by)  REFERENCES users(id),
  CONSTRAINT fk_slots_booked_by FOREIGN KEY (booked_by) REFERENCES users(id),
  CONSTRAINT chk_slot_time CHECK (ends_at > starts_at)
) ENGINE=InnoDB;

-- History of confirmed/cancelled bookings (the slots row holds the current state)
CREATE TABLE bookings (
  id         BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  slot_id    BIGINT UNSIGNED NOT NULL,
  user_id    BIGINT UNSIGNED NOT NULL,
  status     ENUM('confirmed','cancelled') NOT NULL DEFAULT 'confirmed',
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY idx_bookings_user (user_id),
  CONSTRAINT fk_bookings_slot FOREIGN KEY (slot_id) REFERENCES slots(id),
  CONSTRAINT fk_bookings_user FOREIGN KEY (user_id) REFERENCES users(id)
) ENGINE=InnoDB;

-- Makes retries safe: the same key from the same user returns the stored response
CREATE TABLE idempotency_keys (
  user_id       BIGINT UNSIGNED NOT NULL,
  idem_key      VARCHAR(64) NOT NULL,
  request_hash  CHAR(64) NOT NULL,
  response_code SMALLINT NULL,
  response_body JSON NULL,
  created_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (user_id, idem_key),
  CONSTRAINT fk_idem_user FOREIGN KEY (user_id) REFERENCES users(id)
) ENGINE=InnoDB;
