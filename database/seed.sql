-- EcoTrack AI Sample Seed Data (MySQL 8.0+)
-- Demo credentials:
--   Admin:   admin@ecotrack.local   / Admin@123
--   Staff 1: staff@ecotrack.local   / Staff@123
--   Staff 2: elena.staff@ecotrack.local / Staff@123
--   Citizen: citizen@ecotrack.local / Citizen@123

USE ecotrack_db;

INSERT INTO users (id, full_name, email, password_hash, role, is_active) VALUES
(1, 'Maya Patel (Admin)', 'admin@ecotrack.local', 'pbkdf2:sha256:1000000$sPq8LFd0TGrsz7xr$194b31b5ec1930a75dafe81f8dc45be5011c666a72c7bcecaf842092e27bd193', 'admin', 1),
(2, 'Liam Chen (Collector)', 'staff@ecotrack.local', 'pbkdf2:sha256:1000000$swqk7BpnWWidJRsq$0138f8773432001960341fddb90d39a1b73edb3f692164cc76473bf4f70d8e2b', 'staff', 1),
(3, 'Elena Gomez (Collector)', 'elena.staff@ecotrack.local', 'pbkdf2:sha256:1000000$XYg4umKywtfWzOlu$6eb2968118538fdd96b15e28f08f68316714cc54a031950767405b695e5cfd92', 'staff', 1),
(4, 'Alex Rivera (Citizen)', 'citizen@ecotrack.local', 'pbkdf2:sha256:1000000$asUNtg9bhjsLFaUh$1f5f359ba08ac274c23fa2a8d2df56c35838cb135be659cfa0d57f97e2d6a003', 'citizen', 1);

INSERT INTO waste_reports (
    id, user_id, assigned_to, location, normalized_location, description,
    overflow_level, overflow_percentage, waste_category, status,
    priority_score, priority_level, priority_explanation, created_at, collected_at
) VALUES
(1, 4, 2, 'Oak Street Market', 'oak street market', 'Overflowing plastic bottles and packaging near market entrance',
 'critical', 95, 'Plastic', 'pending', 84.17, 'high',
 'Overflow 95% (47.5 pts, 50% wt) + Waiting 48.0h (20.0 pts, 30% wt) + 2 repeated report(s) (13.3 pts, 20% wt) = 80.8/100 (High)',
 DATE_SUB(UTC_TIMESTAMP(), INTERVAL 48 HOUR), NULL),

(2, 4, 2, 'Oak Street Market', 'oak street market', 'Second bin near north stall also at capacity with plastic bags',
 'high', 80, 'Plastic', 'assigned', 70.00, 'high',
 'Overflow 80% (40.0 pts, 50% wt) + Waiting 40.0h (16.7 pts, 30% wt) + 2 repeated report(s) (13.3 pts, 20% wt) = 70.0/100 (High)',
 DATE_SUB(UTC_TIMESTAMP(), INTERVAL 40 HOUR), NULL),

(3, 4, 3, 'Greenwood Park North', 'greenwood park north', 'Compost bin overflowing after weekend picnic',
 'high', 75, 'Organic', 'in_progress', 62.50, 'medium',
 'Overflow 75% (37.5 pts, 50% wt) + Waiting 60.0h (25.0 pts, 30% wt) + 0 repeated report(s) (0.0 pts, 20% wt) = 62.5/100 (Medium)',
 DATE_SUB(UTC_TIMESTAMP(), INTERVAL 60 HOUR), NULL),

(4, 4, 2, 'Central Station Plaza', 'central station plaza', 'Stacked cardboard boxes blocking pedestrian walkway',
 'medium', 55, 'Cardboard', 'collected', 37.50, 'low',
 'Overflow 55% (27.5 pts, 50% wt) + Waiting 24.0h (10.0 pts, 30% wt) + 0 repeated report(s) (0.0 pts, 20% wt) = 37.5/100 (Low)',
 DATE_SUB(UTC_TIMESTAMP(), INTERVAL 72 HOUR), DATE_SUB(UTC_TIMESTAMP(), INTERVAL 48 HOUR)),

(5, 4, 3, 'Riverside Tech Hub', 'riverside tech hub', 'Recycling cage full of aluminum cans and scrap metal',
 'high', 72, 'Metal', 'collected', 42.67, 'medium',
 'Overflow 72% (36.0 pts, 50% wt) + Waiting 16.0h (6.7 pts, 30% wt) + 0 repeated report(s) (0.0 pts, 20% wt) = 42.7/100 (Medium)',
 DATE_SUB(UTC_TIMESTAMP(), INTERVAL 96 HOUR), DATE_SUB(UTC_TIMESTAMP(), INTERVAL 80 HOUR)),

(6, 4, NULL, 'Maple Avenue Block B', 'maple avenue block b', 'Broken glass bottles beside recycling dropoff',
 'medium', 60, 'Glass', 'pending', 35.00, 'low',
 'Overflow 60% (30.0 pts, 50% wt) + Waiting 12.0h (5.0 pts, 30% wt) + 0 repeated report(s) (0.0 pts, 20% wt) = 35.0/100 (Low)',
 DATE_SUB(UTC_TIMESTAMP(), INTERVAL 12 HOUR), NULL),

(7, 4, NULL, 'Oak Street Market', 'oak street market', 'Paper flyers and food cartons piling up behind kiosk',
 'low', 30, 'Paper', 'pending', 30.00, 'low',
 'Overflow 30% (15.0 pts, 50% wt) + Waiting 4.0h (1.7 pts, 30% wt) + 2 repeated report(s) (13.3 pts, 20% wt) = 30.0/100 (Low)',
 DATE_SUB(UTC_TIMESTAMP(), INTERVAL 4 HOUR), NULL);

INSERT INTO waste_predictions (
    report_id, predicted_category, confidence_score, model_version,
    model_available, needs_manual_review, manual_category, reviewed_by, review_notes, reviewed_at
) VALUES
(1, NULL, 0.0000, 'unavailable', 0, 0, 'Plastic', 1, 'Manually verified during seed setup', UTC_TIMESTAMP()),
(2, NULL, 0.0000, 'unavailable', 0, 0, 'Plastic', 1, 'Manually verified during seed setup', UTC_TIMESTAMP()),
(3, NULL, 0.0000, 'unavailable', 0, 0, 'Organic', 1, 'Manually verified during seed setup', UTC_TIMESTAMP()),
(4, NULL, 0.0000, 'unavailable', 0, 0, 'Cardboard', 2, 'Confirmed cardboard at pickup', DATE_SUB(UTC_TIMESTAMP(), INTERVAL 48 HOUR)),
(5, NULL, 0.0000, 'unavailable', 0, 0, 'Metal', 3, 'Confirmed metal cans at pickup', DATE_SUB(UTC_TIMESTAMP(), INTERVAL 80 HOUR)),
(6, NULL, 0.0000, 'unavailable', 0, 1, NULL, NULL, 'Awaiting manual verification or trained MobileNetV2 inference', NULL),
(7, NULL, 0.0000, 'unavailable', 0, 1, NULL, NULL, 'Awaiting manual verification or trained MobileNetV2 inference', NULL);

INSERT INTO collection_logs (report_id, staff_id, previous_status, new_status, notes, created_at) VALUES
(2, 2, 'pending', 'assigned', 'Assigned to Route North-1 morning pickup', DATE_SUB(UTC_TIMESTAMP(), INTERVAL 20 HOUR)),
(3, 3, 'pending', 'assigned', 'Assigned to Parks compost crew', DATE_SUB(UTC_TIMESTAMP(), INTERVAL 30 HOUR)),
(3, 3, 'assigned', 'in_progress', 'Crew en route with organic compactor', DATE_SUB(UTC_TIMESTAMP(), INTERVAL 6 HOUR)),
(4, 2, 'pending', 'in_progress', 'Dispatched flatbed truck for cardboard bales', DATE_SUB(UTC_TIMESTAMP(), INTERVAL 52 HOUR)),
(4, 2, 'in_progress', 'collected', 'All cardboard cleared and transported to recycling center', DATE_SUB(UTC_TIMESTAMP(), INTERVAL 48 HOUR)),
(5, 3, 'pending', 'collected', 'Metal bin emptied and sanitized', DATE_SUB(UTC_TIMESTAMP(), INTERVAL 80 HOUR));
