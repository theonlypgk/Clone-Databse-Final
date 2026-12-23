# SATrack

SATrack is a management system for a small online SAT center, built on MySQL with a Flask web app. It follows a family from the first message to the center, through enrollment and practice, to the official SAT score.

Final group project for COMP3030 Databases and Database Systems, VinUniversity, Fall 2026.

## What it does

| Role | Main tasks |
|---|---|
| Consultant | records inquiries, claims them from a shared queue, enrolls students in classes |
| Tutor | manages practice sets, records results and sees weak question types for students in their own classes, ends a class |
| Admin | manages courses, classes and accounts, assigns waiting inquiries, chooses the Hall of Fame, compares channels by inquiries, conversion and revenue |
| Public | sees the Hall of Fame, without logging in |

One person can hold several roles, which is common in a small center.

![Reports page of the admin](docs/screenshots/admin_reports.png)

*Figure 1. The Reports page, seen by the admin after login. It shows inquiries per channel over time, the share of inquiries that became students, the number of students so far, and enrollments and revenue per channel. The data is invented.*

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

## Project activities: work, output and proof

The project has five activities, plus security requirements. For each one, this section says what the work is, what it produces and how to prove it.

`python scripts/demo.py` prints the proof straight from MySQL and pauses after each part. A number from 1 to 5 runs one part, for example `python scripts/demo.py 3`. Run it after step 4 of the setup. It leaves the sample data unchanged.

### Activity 1: conceptual and logical design

- Work: decide what the system must do, draw the ERD, normalize to 3NF and write the DDL.
- Output: the [design document](docs/design/SATrack_Design_Document.pdf) and [`sql/01_schema.sql`](sql/01_schema.sql). Due 25 December.
- Proof: `demo.py 1` lists the 16 tables in MySQL with their primary keys and the tables they refer to. They match the ERD.

### Activity 2: physical implementation

- Work: build the database in MySQL and load data. The brief asks for at least one view, two stored procedures and one trigger, with indexes or partitions.
- Output: the scripts in [`sql/`](sql) and the data generator. The database has 16 tables, 9 views, 21 triggers, 19 procedures and 5 secondary indexes.
- Proof: `demo.py 2` counts the objects and rows, then takes an inquiry through the procedures: created, claimed, consulted. It also shows the phone number stored encrypted.

### Activity 3: verification and validation

- Work: test that the database refuses wrong data and that every function works.
- Output: 92 automated tests in [`tests/`](tests), summarized in [docs/testing.md](docs/testing.md).
- Proof: `demo.py 3` tries eight wrong changes, such as a score of 805 or a second student in a one-to-one class, and prints the reason MySQL gives for refusing each. `python -m pytest` ends with `92 passed`; it takes over a minute, so run it before the presentation.

### Activity 4: performance testing

- Work: speed up queries and measure them before and after.
- Output: timings and execution plans for five indexes in [docs/performance](docs/performance), on the real data size and on a copy ten times larger.
- Proof: `demo.py 4` runs one query without and with its index. The plan changes from reading all 755 inquiries to reading 25. It then prints the results of the eight sample reports.

### Security requirements

- Work: give each role only the rights it needs, encrypt sensitive fields and prevent SQL injection.
- Output: [`sql/05_security.sql`](sql/05_security.sql) with five roles, encrypted contacts and salted password hashes.
- Proof: `demo.py 5` logs in to MySQL as each role and shows it being refused, for example an admin reading phone numbers. It then shows the hashes and a login with injection text that finds no user.

### Activity 5: final presentation

- Work: a demonstration of 10 to 15 minutes covering CRUD, reports and admin functions, and a response to peer feedback.
- Output: slides and the final report, due 27 December, and the presentation on 28 December. The answers to the peer review are in section 9 of the design document.
- Proof: the website, following the walkthrough below.

### Demo walkthrough on the website

1. Open the home page. The Hall of Fame needs no login.
2. Log in as `admin_lan` and open Classes. Try to open a SAT Math class with the tutor `kp`, who teaches Verbal. A trigger refuses it.
3. Choose SAT 1400+ with `kp` and a start date in the future. The class is saved.
4. Log in as `kp`. Add an inquiry, claim it and mark it as consulted.
5. On the same page, enroll a student in the new class. The inquiry becomes enrolled.
6. Open Inquiries, then search, filter by status and sort.
7. Open Progress and the new student. Add a practice result, change the number of wrong answers, then delete it.
8. Open a student with more practice to see the weakest question types and the progress chart.
9. Log in as `admin_lan` and open Reports: inquiries by day, month and year, and conversion and revenue per channel.
10. Still as `admin_lan`, open `/consultant/inquiries`. The page is refused, because an admin cannot see phone numbers.

To return to the original data, run `setup_db.py` and `generate_data.py` again.

## Tests and performance

```
python -m pytest                              92 tests; rebuilds the database
python scripts/benchmark.py                   query times with and without each index
```

For the larger data set, run `setup_db.py`, then `generate_data.py --scale 10`, then `benchmark.py`. Results are in [docs/performance](docs/performance), and [docs/testing.md](docs/testing.md) lists what the tests cover. On ten times the real data, the indexes cut the time of the five measured queries by at least half, and every report runs in under 20 ms.

## Database design

![Entity-relationship diagram](docs/erd/erd.png)

*Figure 2. ER diagram of the 16 tables and the RESULTS supertype in Crow's foot notation. Solid lines are identifying relationships and dashed lines are non-identifying.*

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
scripts/        setup, sample data, demo and benchmark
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
