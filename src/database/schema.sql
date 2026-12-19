CREATE DATABASE IF NOT EXISTS campus_event_hub CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE campus_event_hub;

CREATE TABLE IF NOT EXISTS users (
    userID INT AUTO_INCREMENT PRIMARY KEY,
    fullName VARCHAR(100) NOT NULL,
    universityEmail VARCHAR(120) NOT NULL UNIQUE,
    hashedPassword VARCHAR(255) NOT NULL,
    role VARCHAR(30) NOT NULL DEFAULT 'Student',
    contactPhone VARCHAR(20) NULL,
    bio TEXT NULL,
    profilePicture VARCHAR(255) NULL,
    isFirstLogin BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS clubs (
    clubID INT AUTO_INCREMENT PRIMARY KEY,
    leaderID INT NOT NULL,
    clubName VARCHAR(100) NOT NULL UNIQUE,
    description TEXT NOT NULL,
    category VARCHAR(50) NOT NULL,
    creationDate DATE NOT NULL,
    approvalStatus VARCHAR(20) NOT NULL DEFAULT 'Pending',
    CONSTRAINT fk_clubs_leader FOREIGN KEY (leaderID) REFERENCES users(userID) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS club_memberships (
    membershipID INT AUTO_INCREMENT PRIMARY KEY,
    userID INT NOT NULL,
    clubID INT NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'Pending',
    appliedAt DATETIME NOT NULL,
    reviewedAt DATETIME NULL,
    UNIQUE KEY uq_user_club (userID, clubID),
    CONSTRAINT fk_memberships_user FOREIGN KEY (userID) REFERENCES users(userID) ON DELETE CASCADE,
    CONSTRAINT fk_memberships_club FOREIGN KEY (clubID) REFERENCES clubs(clubID) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS club_announcements (
    announcementID INT AUTO_INCREMENT PRIMARY KEY,
    clubID INT NOT NULL,
    title VARCHAR(150) NOT NULL,
    content TEXT NOT NULL,
    createdAt DATETIME NOT NULL,
    CONSTRAINT fk_announcements_club FOREIGN KEY (clubID) REFERENCES clubs(clubID) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS events (
    eventID INT AUTO_INCREMENT PRIMARY KEY,
    clubID INT NOT NULL,
    title VARCHAR(150) NOT NULL,
    description TEXT NOT NULL,
    category VARCHAR(50) NOT NULL DEFAULT 'General',
    eventDate DATE NOT NULL,
    timeSlot VARCHAR(50) NOT NULL,
    venueLocation VARCHAR(100) NOT NULL,
    maxCapacity INT NOT NULL,
    availableSeats INT NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'Published',
    posterImagePath VARCHAR(255) NULL,
    cancellationReason TEXT NULL,
    CONSTRAINT fk_events_club FOREIGN KEY (clubID) REFERENCES clubs(clubID) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS registrations (
    registrationID INT AUTO_INCREMENT PRIMARY KEY,
    userID INT NOT NULL,
    eventID INT NOT NULL,
    registrationDate DATETIME NOT NULL,
    attendanceStatus VARCHAR(20) NOT NULL DEFAULT 'Registered',
    waitlistPosition INT NOT NULL DEFAULT 0,
    CONSTRAINT fk_registrations_user FOREIGN KEY (userID) REFERENCES users(userID) ON DELETE CASCADE,
    CONSTRAINT fk_registrations_event FOREIGN KEY (eventID) REFERENCES events(eventID) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS tickets (
    ticketID INT AUTO_INCREMENT PRIMARY KEY,
    registrationID INT NOT NULL UNIQUE,
    qrCodePayload VARCHAR(255) NOT NULL UNIQUE,
    issuanceTimestamp DATETIME NOT NULL,
    isUsed BOOLEAN NOT NULL DEFAULT FALSE,
    CONSTRAINT fk_tickets_registration FOREIGN KEY (registrationID) REFERENCES registrations(registrationID) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS budgets (
    budgetID INT AUTO_INCREMENT PRIMARY KEY,
    clubID INT NOT NULL,
    academicSemester VARCHAR(30) NOT NULL,
    allocatedAmount DECIMAL(10, 2) NOT NULL,
    remainingBalance DECIMAL(10, 2) NOT NULL,
    CONSTRAINT fk_budgets_club FOREIGN KEY (clubID) REFERENCES clubs(clubID) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS expenses (
    expenseID INT AUTO_INCREMENT PRIMARY KEY,
    budgetID INT NOT NULL,
    amount DECIMAL(10, 2) NOT NULL,
    category VARCHAR(50) NOT NULL,
    receiptImagePath VARCHAR(255) NOT NULL,
    submissionDate DATE NOT NULL,
    auditStatus VARCHAR(20) NOT NULL DEFAULT 'Pending Audit',
    CONSTRAINT fk_expenses_budget FOREIGN KEY (budgetID) REFERENCES budgets(budgetID) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS event_feedback (
    feedbackID INT AUTO_INCREMENT PRIMARY KEY,
    eventID INT NOT NULL,
    userID INT NOT NULL,
    rating INT NOT NULL,
    comment TEXT NULL,
    submittedAt DATETIME NOT NULL,
    UNIQUE KEY uq_event_user_feedback (eventID, userID),
    CONSTRAINT fk_feedback_event FOREIGN KEY (eventID) REFERENCES events(eventID) ON DELETE CASCADE,
    CONSTRAINT fk_feedback_user FOREIGN KEY (userID) REFERENCES users(userID) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS notifications (
    notificationID INT AUTO_INCREMENT PRIMARY KEY,
    userID INT NOT NULL,
    title VARCHAR(150) NOT NULL,
    message TEXT NOT NULL,
    notifType VARCHAR(30) NOT NULL DEFAULT 'General',
    isRead BOOLEAN NOT NULL DEFAULT FALSE,
    createdAt DATETIME NOT NULL,
    INDEX idx_notifications_user (userID),
    CONSTRAINT fk_notifications_user FOREIGN KEY (userID) REFERENCES users(userID) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS faqs (
    faqID INT AUTO_INCREMENT PRIMARY KEY,
    category VARCHAR(50) NOT NULL,
    question VARCHAR(255) NOT NULL,
    answer TEXT NOT NULL,
    displayOrder INT NOT NULL DEFAULT 0,
    INDEX idx_faqs_category (category)
);