# Deployment & Execution Guide — Campus Event & Student Club Hub

## 1. Local Setup (Python / Flask)
1. Create virtual environment: `python -m venv venv`
2. Activate it: `source venv/bin/activate` (Windows: `venv\Scripts\activate`)
3. Install dependencies: `pip install -r requirements.txt`
4. Copy env template: `cp .env.example .env`
5. Seed database & run: `python src/seed.py && python src/app.py`

## 2. Docker Container Execution
1. Build image: `docker build -t campus-event-hub .`
2. Run container: `docker run -d -p 5000:5000 --name campus-hub campus-event-hub`
3. Open `http://localhost:5000`

## 3. Running Automated Tests
Run `pytest -v` from the repository root.
