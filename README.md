# EcoTrack AI — Smart Waste Management Platform

EcoTrack AI is a full-stack environmental technology platform built with **Python Flask**, **MySQL**, **HTML/CSS/JavaScript**, **Chart.js**, and a **TensorFlow / MobileNetV2** waste image classification pipeline.

## Key Features

1. **Operations Dashboard** — Real SQL metrics for total reports, pending reports, completed collections, active high-priority incidents, waste category distribution, and 7-day submission vs. collection trends.
2. **Waste Reporting** — Citizens submit waste reports with location, optional GPS coordinates, overflow level/percentage, notes, and validated image uploads (`PNG`, `JPG`, `WEBP` up to 5 MB).
3. **AI Waste Classification (TensorFlow / MobileNetV2)** — Supports 6 waste classes (`Plastic`, `Paper`, `Metal`, `Glass`, `Organic`, `Cardboard`) via transfer learning & fine-tuning (`ml/train_mobilenetv2.py`). If a trained `.keras` model is not yet present or confidence falls below `ML_CONFIDENCE_THRESHOLD`, predictions are **never fabricated**; reports are transparently flagged for **Manual Review**.
4. **Smart Priority Engine** — Scores every report `0–100` using:
   - Overflow percentage: **50%**
   - Waiting time (72h SLA window): **30%**
   - Repeated reports at normalized location (30-day window): **20%**
   - Classifies into `high` (>= 70), `medium` (40–69.9), or `low` (< 40) with a human-readable explanation.
5. **Collection Management** — Role-restricted (`staff`, `admin`) prioritized dispatch queue, staff assignment, status updates (`pending`, `assigned`, `in_progress`, `collected`, `rejected`), and persistent audit logs (`collection_logs`).
6. **Admin Dashboard** — Role-restricted (`admin`) user role/status management, report deletion, location-wise hotspot analytics, and staff collection performance metrics.

---

## Project Structure

- [run.py](run.py) — CLI entrypoint (`--init-sqlite`, `--seed`) and Gunicorn WSGI target (`run:app`).
- [app/__init__.py](app/__init__.py) — Flask app factory, blueprint registration, upload serving, and JSON error handlers.
- [app/config.py](app/config.py) — Environment-driven configuration (`.env`).
- [app/db.py](app/db.py) — Database layer supporting MySQL (`PyMySQL`) for production and SQLite for local testing.
- [app/auth.py](app/auth.py) — PBKDF2-SHA256 password hashing, timed signed Bearer tokens, and `@login_required` / `@roles_required` decorators.
- [app/services/priority.py](app/services/priority.py) — Smart Priority Engine (50% / 30% / 20% weighted scoring & explanation).
- [app/services/classifier.py](app/services/classifier.py) — MobileNetV2 inference wrapper with honest manual-review fallback when no trained model exists.
- [app/services/uploads.py](app/services/uploads.py) — Secure image validation (extension allowlist, Pillow verification, UUID rename, re-encoding).
- [app/routes/](app/routes) — Modular Flask blueprints (`auth_routes.py`, `report_routes.py`, `collection_routes.py`, `dashboard_routes.py`, `admin_routes.py`).
- [app/templates/index.html](app/templates/index.html) & [app/static/](app/static) — Responsive green-and-white SPA dashboard, forms, tables, and Chart.js visualizations.
- [database/schema.sql](database/schema.sql) & [database/seed.sql](database/seed.sql) — MySQL `ecotrack_db` schema and sample seed data.
- [ml/train_mobilenetv2.py](ml/train_mobilenetv2.py) & [ml/evaluate_model.py](ml/evaluate_model.py) — Real TensorFlow MobileNetV2 training and evaluation scripts.

---

## Linux Installation & Running Guide (Ubuntu / Debian)

### 1. System Packages & Python Environment

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip mysql-server libmysqlclient-dev
git clone <your-repo-url> ecotrack-ai
cd ecotrack-ai

python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

*(You can also run `./setup_linux.sh` to automate environment setup.)*

### 2. Configure MySQL (`ecotrack_db`)

```bash
sudo systemctl enable --now mysql
sudo mysql
```

Inside the MySQL shell:

```sql
CREATE DATABASE IF NOT EXISTS ecotrack_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS 'ecotrack_user'@'localhost' IDENTIFIED BY 'StrongPasswordHere!';
GRANT ALL PRIVILEGES ON ecotrack_db.* TO 'ecotrack_user'@'localhost';
FLUSH PRIVILEGES;
EXIT;
```

Load the schema and sample data:

```bash
mysql -u ecotrack_user -p ecotrack_db < database/schema.sql
mysql -u ecotrack_user -p ecotrack_db < database/seed.sql
```

### 3. Environment Variables (`.env`)

```bash
cp .env.example .env
```

Edit `.env`:
- Set `SECRET_KEY` to a long random string (`python3 -c "import secrets; print(secrets.token_hex(32))"`).
- Set `DB_BACKEND=mysql` and update `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DATABASE=ecotrack_db`.

### 4. (Optional) Train & Enable the MobileNetV2 Classifier

See [ml/README.md](ml/README.md) for dataset folder instructions:

```bash
pip install tensorflow scikit-learn
python3 ml/train_mobilenetv2.py --data-dir ml/dataset --epochs 12 --fine-tune-epochs 8
python3 ml/evaluate_model.py --data-dir ml/dataset_test
```

When `ml/models/ecotrack_mobilenetv2.keras` and `ml/models/class_labels.json` exist and TensorFlow is installed, EcoTrack AI automatically activates live AI classification. Without them, it operates honestly in Manual Review mode.

### 5. Run the Application

The Render Blueprint in `render.yaml` uses SQLite on a persistent disk, generates a secret key, and restricts inbound access to the configured IP ranges. The IP allowlist requires a Render Scale or Enterprise workspace. The first deployment initializes the database and seeds the demo accounts. For other production hosts, configure a persistent database and set the matching `DB_BACKEND` and connection variables.

Development server:

```bash
python3 run.py --host 0.0.0.0 --port 5000
```

Production WSGI server on Linux:

```bash
gunicorn -w 4 -b 0.0.0.0:5000 run:app
```

Open `http://localhost:5000` in your browser.

---

## Seeded Demo Accounts

| Role | Email | Password |
| :--- | :--- | :--- |
| Admin | `admin@ecotrack.local` | `Admin@123` |
| Staff | `staff@ecotrack.local` | `Staff@123` |
| Staff | `elena.staff@ecotrack.local` | `Staff@123` |
| Citizen | `citizen@ecotrack.local` | `Citizen@123` |

---

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```
