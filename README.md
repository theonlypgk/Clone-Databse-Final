# SATrack

SATrack is a management system for a small online SAT center, built on MySQL with a Flask web app. It follows a family from the first message to the center, through enrollment and practice, to the official SAT score.

Final group project for COMP3030 Databases and Database Systems, VinUniversity, Fall 2026.

![Channel reports](docs/screenshots/admin_reports.png)

## What it does

| Role | Main tasks |
|---|---|
| Consultant | records inquiries, claims them from a shared queue, enrolls students in classes |
| Tutor | manages practice sets, records results and sees weak question types for students in their own classes, ends a class |
| Admin | manages courses, classes and accounts, assigns waiting inquiries, chooses the Hall of Fame, compares channels by inquiries, conversion and revenue |
| Public | sees the Hall of Fame, without logging in |

One person can hold several roles, which is common in a small center.

## Setup

You need Python 3.10 or later and a running MySQL 8.0 or 8.4 server. The commands below are for a terminal opened in the project folder.

On Windows you can double-click `scripts\setup_windows.bat`, which runs steps 1 to 4 and starts the website.

1. Create a virtual environment and install the packages.

   ```
   python -m venv .venv
   .venv\Scripts\activate          (Windows)
   source .venv/bin/activate       (macOS, Linux)
   pip install -r requirements.txt
   ```

2. Create the settings file. The script asks for your MySQL root password, writes `.env` with random secrets, and prints the demo password.

   ```
   python scripts/init_env.py
   ```

3. Build the database. This drops an existing database called `satrack`.

   ```
   python scripts/setup_db.py
   ```

4. Load the sample data: about 250 students and 40,000 practice attempts from 2022 to 2026.

   ```
   python scripts/generate_data.py
   ```

5. Start the website and open http://127.0.0.1:5000.

   ```
   python run.py
   ```

### Demo accounts

All of them use the `DEMO_PASSWORD` in your `.env`.

| Username | Roles |
|---|---|
| `admin_lan` | admin |
| `sales_minh` | consultant |
| `kp` | consultant and Verbal tutor |
| `co_ha` | Math tutor |
| `thay_nam` | consultant and tutor for both subjects |

## Tests and performance

```
python -m pytest                              92 tests; rebuilds the database
python scripts/benchmark.py                   query times with and without each index
```

For the larger data set, run `setup_db.py`, then `generate_data.py --scale 10`, then `benchmark.py`. Results are in [docs/performance](docs/performance), and [docs/testing.md](docs/testing.md) lists what the tests cover. On ten times the real data, the indexes cut the time of the five measured queries by at least half, and every report runs in under 20 ms.

## Database design

![Entity-relationship diagram](docs/erd/erd.png)

The full design, with requirements, business rules, normalization and the reasons behind each choice, is in the [design document](docs/design/SATrack_Design_Document.pdf).

- 16 tables in third normal form, with triggers for the rules that constraints cannot express.
- Stored procedures for every multi-step operation. Claiming an inquiry and taking the last seat lock their rows, so two users cannot both succeed.
- Nine views, four of them with window functions.
- Five secondary indexes, each measured before and after.

## Security

- The app uses five MySQL accounts, one per kind of work, each with only the rights it needs.
- Phone numbers and emails are encrypted with `aes_encrypt`. The key stays in `.env`, which git ignores.
- Passwords are salted SHA-256 hashes. A production system would use bcrypt.
- Every query is a prepared statement, and every form carries a CSRF token.

## Project layout

```
app/            Flask app: one file per role, templates and static files
docs/
  design/       design document (PDF and LaTeX source)
  erd/          ER diagrams and the script that draws them
  performance/  benchmark results with execution plans
  screenshots/  pages of the web app
  testing.md    what the tests cover
scripts/        setup, sample data and benchmark
sql/            numbered scripts: schema, views and indexes, triggers,
                procedures, security, reference data, sample queries
tests/          automated tests (pytest)
run.py          starts the web app
```

## Known limits

- Tracking of tuition payments, attendance and individual test answers are out of scope.
- Emails cannot be searched, because they are stored encrypted.
- Class fees give the revenue of a channel. Discounts and refunds are not recorded.
- The app runs on Flask's development server and is meant for local use.

## Team Nghịch tử DS

| Member | Student ID | Work |
|---|---|---|
| Phùng Gia Khánh | V202502792 | database, security, performance |
| Trần Minh Phú | V202502173 | web application, testing, slides |
| Trần Chí Minh | V202502890 | design document, README, final report |
