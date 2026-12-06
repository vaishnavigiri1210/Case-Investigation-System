USE `case-system`;


SET @password_hash = '$argon2id$v=19$m=65536,t=3,p=4$ayOV6ksy3Du0KzJ0UYKxFA$PMCZ0BYg+nyrZ9+KRaWCViSlRBAcQummXAgHXjwp1co';

INSERT INTO users
(full_name, email, password_hash, role, station_id, is_active)
VALUES
('System Administrator', 'admin@police.local',
 @password_hash, 'ADMIN', NULL, 1);

SET @admin_id = LAST_INSERT_ID();




INSERT INTO stations
(station_code, station_name, district, state, is_active)
VALUES
('PS001', 'Shivajinagar Police Station', 'Pune', 'Maharashtra', 1),
('PS002', 'Kothrud Police Station', 'Pune', 'Maharashtra', 1),
('PS003', 'Hadapsar Police Station', 'Pune', 'Maharashtra', 1),
('PS004', 'Kondhwa Police Station', 'Pune', 'Maharashtra', 1),
('PS005', 'Deccan Police Station', 'Pune', 'Maharashtra', 1),
('PS006', 'Swargate Police Station', 'Pune', 'Maharashtra', 1);




INSERT INTO users
(full_name, email, password_hash, badge_number,
 role, station_id, is_active, created_by)
VALUES
('Chief Officer 1', 'chief1@police.local', @password_hash,
 'CH001', 'STATION_OFFICER',
 (SELECT id FROM stations WHERE station_code='PS001'), 1, @admin_id),

('Chief Officer 2', 'chief2@police.local', @password_hash,
 'CH002', 'STATION_OFFICER',
 (SELECT id FROM stations WHERE station_code='PS002'), 1, @admin_id),

('Chief Officer 3', 'chief3@police.local', @password_hash,
 'CH003', 'STATION_OFFICER',
 (SELECT id FROM stations WHERE station_code='PS003'), 1, @admin_id),

('Chief Officer 4', 'chief4@police.local', @password_hash,
 'CH004', 'STATION_OFFICER',
 (SELECT id FROM stations WHERE station_code='PS004'), 1, @admin_id),

('Chief Officer 5', 'chief5@police.local', @password_hash,
 'CH005', 'STATION_OFFICER',
 (SELECT id FROM stations WHERE station_code='PS005'), 1, @admin_id),

('Chief Officer 6', 'chief6@police.local', @password_hash,
 'CH006', 'STATION_OFFICER',
 (SELECT id FROM stations WHERE station_code='PS006'), 1, @admin_id);



INSERT INTO users
(full_name, email, password_hash, badge_number,
 role, station_id, is_active, created_by)
VALUES

-- PS001: Chief Officer 1
('Investigation Officer 1', 'io1@police.local', @password_hash,
 'IO001', 'INVESTIGATOR',
 (SELECT id FROM stations WHERE station_code='PS001'), 1, @admin_id),

('Investigation Officer 2', 'io2@police.local', @password_hash,
 'IO002', 'INVESTIGATOR',
 (SELECT id FROM stations WHERE station_code='PS001'), 1, @admin_id),

('Investigation Officer 3', 'io3@police.local', @password_hash,
 'IO003', 'INVESTIGATOR',
 (SELECT id FROM stations WHERE station_code='PS001'), 1, @admin_id),

-- PS002: Chief Officer 2
('Investigation Officer 4', 'io4@police.local', @password_hash,
 'IO004', 'INVESTIGATOR',
 (SELECT id FROM stations WHERE station_code='PS002'), 1, @admin_id),

('Investigation Officer 5', 'io5@police.local', @password_hash,
 'IO005', 'INVESTIGATOR',
 (SELECT id FROM stations WHERE station_code='PS002'), 1, @admin_id),

('Investigation Officer 6', 'io6@police.local', @password_hash,
 'IO006', 'INVESTIGATOR',
 (SELECT id FROM stations WHERE station_code='PS002'), 1, @admin_id),

-- PS003: Chief Officer 3
('Investigation Officer 7', 'io7@police.local', @password_hash,
 'IO007', 'INVESTIGATOR',
 (SELECT id FROM stations WHERE station_code='PS003'), 1, @admin_id),

('Investigation Officer 8', 'io8@police.local', @password_hash,
 'IO008', 'INVESTIGATOR',
 (SELECT id FROM stations WHERE station_code='PS003'), 1, @admin_id),

('Investigation Officer 9', 'io9@police.local', @password_hash,
 'IO009', 'INVESTIGATOR',
 (SELECT id FROM stations WHERE station_code='PS003'), 1, @admin_id),

-- PS004: Chief Officer 4
('Investigation Officer 10', 'io10@police.local', @password_hash,
 'IO010', 'INVESTIGATOR',
 (SELECT id FROM stations WHERE station_code='PS004'), 1, @admin_id),

('Investigation Officer 11', 'io11@police.local', @password_hash,
 'IO011', 'INVESTIGATOR',
 (SELECT id FROM stations WHERE station_code='PS004'), 1, @admin_id),

('Investigation Officer 12', 'io12@police.local', @password_hash,
 'IO012', 'INVESTIGATOR',
 (SELECT id FROM stations WHERE station_code='PS004'), 1, @admin_id),

-- PS005: Chief Officer 5
('Investigation Officer 13', 'io13@police.local', @password_hash,
 'IO013', 'INVESTIGATOR',
 (SELECT id FROM stations WHERE station_code='PS005'), 1, @admin_id),

('Investigation Officer 14', 'io14@police.local', @password_hash,
 'IO014', 'INVESTIGATOR',
 (SELECT id FROM stations WHERE station_code='PS005'), 1, @admin_id),

('Investigation Officer 15', 'io15@police.local', @password_hash,
 'IO015', 'INVESTIGATOR',
 (SELECT id FROM stations WHERE station_code='PS005'), 1, @admin_id),

-- PS006: Chief Officer 6
('Investigation Officer 16', 'io16@police.local', @password_hash,
 'IO016', 'INVESTIGATOR',
 (SELECT id FROM stations WHERE station_code='PS006'), 1, @admin_id),

('Investigation Officer 17', 'io17@police.local', @password_hash,
 'IO017', 'INVESTIGATOR',
 (SELECT id FROM stations WHERE station_code='PS006'), 1, @admin_id),

('Investigation Officer 18', 'io18@police.local', @password_hash,
 'IO018', 'INVESTIGATOR',
 (SELECT id FROM stations WHERE station_code='PS006'), 1, @admin_id);

  
 SELECT role, COUNT(*) AS total
FROM users
GROUP BY role;

SELECT
    s.station_code,
    s.station_name,
    u.full_name AS chief_officer,
    COUNT(io.id) AS investigation_officers
FROM stations s
LEFT JOIN users u
    ON u.station_id = s.id
    AND u.role = 'STATION_OFFICER'
LEFT JOIN users io
    ON io.station_id = s.id
    AND io.role = 'INVESTIGATOR'
GROUP BY s.id, s.station_code, s.station_name, u.full_name
ORDER BY s.id;

SELECT id, full_name, email, role, station_id
FROM users
ORDER BY id;