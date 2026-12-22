"""Fill the database with five years of sample data (Jan 2022 to Dec 2026).

    python scripts/generate_data.py            about 250 students
    python scripts/generate_data.py --scale 10 the larger copy used for index tests

Inquiries, claims, enrollments and class endings go through the stored procedures,
so every trigger runs as it does in daily use. The random seed is fixed: the same
command always gives the same data.
"""
import argparse
import json
import random
from datetime import date, timedelta

from faker import Faker

from common import root_connection, setting

FIRST_MONTH, LAST_DAY = date(2022, 1, 1), date(2026, 12, 20)
CLASS_MONTHS = 3
# Share of inquiries and chance of enrolling for each channel_id
CHANNELS = {1: (0.32, 0.27), 2: (0.24, 0.20), 3: (0.14, 0.40), 4: (0.14, 0.46), 5: (0.16, 0.62)}
# More inquiries before summer and at the start of the school year
SEASON = [0.8, 0.7, 1.0, 1.0, 1.3, 1.6, 1.4, 1.1, 1.2, 0.9, 0.7, 1.0]
COURSES = {1: ("SAT Foundation", 0.36, 10), 2: ("SAT 1400+", 0.32, 8),
           3: ("SAT Math", 0.18, 10), 4: ("SAT Private", 0.14, 1)}
# Group courses start once a quarter, private classes any month
INTAKES = (1, 4, 7, 10)
MIDDLE_NAMES = ("Minh", "Gia", "Thu", "Ngọc", "Đức", "Hoàng", "Khánh", "Phương", "Quang", "Thanh")
GIVEN_NAMES = ("An", "Anh", "Bảo", "Bình", "Châu", "Chi", "Dũng", "Duy", "Giang", "Hà", "Hân", "Hiếu", "Huy",
               "Khoa", "Lan", "Linh", "Long", "Mai", "Nam", "Ngân", "Nhi", "Phong", "Phúc", "Quân", "Sơn",
               "Thảo", "Trang", "Trí", "Tú", "Uyên", "Vy", "Yến")
SAT_MONTHS = (3, 5, 6, 8, 10, 11, 12)


def add_months(day, months):
    index = day.year * 12 + day.month - 1 + months
    return date(index // 12, index % 12 + 1, 1)


def next_start(course, month):
    """First month from `month` on in which this course opens a class."""
    while course != 4 and month.month not in INTAKES:
        month = add_months(month, 1)
    return month


def first_saturday(month):
    return month + timedelta(days=(5 - month.weekday()) % 7)


class Generator:
    def __init__(self, conn, scale):
        self.conn, self.cur, self.scale = conn, conn.cursor(), scale
        self.rng = random.Random(42)
        self.fake = Faker("vi_VN")
        self.fake.seed_instance(42)
        self.key = setting("AES_KEY")
        self.seats = {}        # (course, month, section) -> seats left
        self.students = {}     # student_id -> facts used for practice and scores
        self.returning = {}    # month -> student ids who take another course
        self.phones = set()
        self.known = []        # phone numbers of earlier contacts

    def call(self, name, *args):
        return self.cur.callproc(name, args)

    def staff(self):
        password = setting("DEMO_PASSWORD")
        people = [("admin_lan", True, None, None), ("sales_minh", False, None, 30),
                  ("kp", False, "verbal", 20), ("co_ha", False, "math", None),
                  ("thay_nam", False, "math", 10)]
        # The larger copy needs more staff, or everyone reaches the open-inquiry cap
        people += [(f"consultant_{n}", False, None, 50) for n in range(2, self.scale + 1)]
        ids = {}
        for username, is_admin, subject, cap in people:
            ids[username] = self.call("sp_create_user", username, password,
                                      is_admin, subject, cap, 0)[5]
        self.consultants = [ids["sales_minh"], ids["kp"], ids["thay_nam"]]
        self.weights = [6, 3, 1]
        for n in range(2, self.scale + 1):
            self.consultants.append(ids[f"consultant_{n}"])
            self.weights.append(10)
        self.verbal, self.math = [ids["kp"]], [ids["co_ha"], ids["thay_nam"]]

    def practice_sets(self):
        self.cur.execute("select type_id, section, type_name, category from question_types order by type_id")
        rows = []
        for type_id, _, name, category in self.cur.fetchall():
            for n in range(1, 7 if category == "single" else 16):
                size = self.rng.choice((8, 10, 12)) if category == "single" else \
                    5 if name == "Reading 5-9" else self.rng.choice((10, 12, 15))
                kind = "Drill" if category == "single" else "Set"
                rows.append((type_id, f"{name} - {kind} {n}", size))
        self.cur.executemany(
            "insert into tests (type_id, test_name, num_questions) values (%s, %s, %s)", rows)
        self.conn.commit()
        self.cur.execute("""select t.test_id, t.type_id, t.num_questions, q.section
                            from tests t join question_types q on q.type_id = t.type_id
                            order by t.test_id""")
        self.tests = self.cur.fetchall()

    def name(self):
        return f"{self.fake.last_name()} {self.rng.choice(MIDDLE_NAMES)} {self.rng.choice(GIVEN_NAMES)}"

    def phone(self):
        while True:
            number = "0" + self.rng.choice("35789") + "".join(self.rng.choices("0123456789", k=8))
            if number not in self.phones:
                self.phones.add(number)
                return number

    def seat(self, course, month):
        """Return the section with a free seat, opening a new one when needed."""
        section = 1
        while (course, month, section) in self.seats and not self.seats[course, month, section]:
            section += 1
        slot = (course, month, section)
        if slot not in self.seats:
            size = COURSES[course][2]
            tutors = self.math if course == 3 else self.verbal + self.math if course == 4 else self.verbal
            self.cur.execute("insert into classes values (%s, %s, %s, %s, %s)",
                             (*slot, self.rng.choice(tutors), size))
            self.conn.commit()
            self.seats[slot] = size
        self.seats[slot] -= 1
        return section

    def new_inquiry(self, month):
        rng = self.rng
        days = (min(add_months(month, 1), LAST_DAY + timedelta(days=1)) - month).days
        day = month + timedelta(days=rng.randrange(days))
        channel = rng.choices(list(CHANNELS), [c[0] for c in CHANNELS.values()])[0]
        if self.known and rng.random() < 0.08:
            name, phone, email = None, rng.choice(self.known), None
        else:
            name, phone = self.name(), self.phone()
            email = f"{phone}@example.com" if rng.random() < 0.6 else None
            self.known.append(phone)
        inquiry = self.call("sp_create_inquiry", name, phone, email, channel, day, self.key, 0, 0)[6]
        if (LAST_DAY - day).days < 6:
            return                                   # still in the queue
        consultant = rng.choices(self.consultants, self.weights)[0]
        self.call("sp_claim_inquiry", inquiry, consultant)
        if (LAST_DAY - day).days < 10:
            return                                   # claimed, not yet called
        if rng.random() < 0.06:
            self.call("sp_set_inquiry_status", inquiry, consultant, "dropped")
            return
        self.call("sp_set_inquiry_status", inquiry, consultant, "consulted")
        if (LAST_DAY - day).days < 16:
            return
        if rng.random() >= CHANNELS[channel][1]:
            self.call("sp_set_inquiry_status", inquiry, consultant, "dropped")
            return
        enrolled_on = min(day + timedelta(days=rng.randint(2, 8)), LAST_DAY)
        people = []
        for _ in range(2 if rng.random() < 0.05 else 1):
            course = rng.choices(list(COURSES), [c[1] for c in COURSES.values()])[0]
            start = next_start(course, add_months(month, 1))
            people.append({"full_name": self.name(), "grad_year": start.year + rng.choice((0, 1, 1, 2)),
                           "target_score": rng.choice((1300, 1350, 1400, 1450, 1500, 1550)),
                           "hof_consent": int(rng.random() < 0.65), "course_id": course,
                           "start_month": start.isoformat(), "section_no": self.seat(course, start)})
        self.call("sp_enroll_inquiry", inquiry, consultant, json.dumps(people), enrolled_on)
        self.cur.execute("select student_id from students where inquiry_id = %s order by student_id", (inquiry,))
        for (student,), person in zip(self.cur.fetchall(), people):
            start = date.fromisoformat(person["start_month"])
            self.students[student] = {"start": start, "course": person["course_id"],
                                      "level": rng.uniform(0.18, 0.5)}
            if person["course_id"] == 1 and rng.random() < 0.35:
                self.returning.setdefault(next_start(2, add_months(start, rng.choice((3, 6)))), []).append(student)
            if rng.random() < 0.04:
                self.call("sp_withdraw_student", student, person["course_id"], start, person["section_no"])
                self.students[student]["left"] = True

    def timeline(self):
        month = FIRST_MONTH
        while month <= LAST_DAY:
            for course, start, section in [k for k in self.seats if add_months(k[1], CLASS_MONTHS) == month]:
                self.cur.execute("""select count(*) from enrollments where course_id = %s and
                                    start_month = %s and section_no = %s and status = 'studying'""",
                                 (course, start, section))
                if self.cur.fetchone()[0]:
                    self.call("sp_complete_class", course, start, section)
            for student in self.returning.pop(month, []):
                if not self.students[student].get("left"):
                    self.call("sp_enroll_existing", student, 2, month, self.seat(2, month),
                              month - timedelta(days=5))
            # The average is spread over the year by SEASON
            for _ in range(round(11.9 * self.scale * SEASON[month.month - 1])):
                self.new_inquiry(month)
            month = add_months(month, 1)

    def practice(self):
        rng, rows = self.rng, []
        for student, facts in self.students.items():
            pool = [t for t in self.tests if facts["course"] != 3 or t[3] == "math"]
            count = min(len(pool), max(5, round(rng.gauss(178 if facts["course"] != 3 else 100, 20))))
            if facts.get("left"):
                count //= 5
            weak = {t[1]: facts["level"] * rng.uniform(0.5, 1.9) for t in pool}
            day, step, done = facts["start"], 150 / count, {}
            for i, (test, type_id, size, _) in enumerate(rng.sample(pool, count)):
                taken = day + timedelta(days=int(i * step))
                if taken > LAST_DAY:
                    break
                done[type_id] = done.get(type_id, 0) + 1
                rate = min(0.9, weak[type_id] * 0.85 ** (done[type_id] - 1))
                rows.append((student, test, taken, sum(rng.random() < rate for _ in range(size))))
        for i in range(0, len(rows), 1000):
            self.cur.executemany("insert into attempts values (%s, %s, %s, %s)", rows[i:i + 1000])
            self.conn.commit()

    def scores(self):
        rng, mocks, officials = self.rng, [], []

        def score(base):
            return max(200, min(800, round(base + rng.gauss(0, 20), -1)))

        for student, facts in self.students.items():
            if facts.get("left"):
                continue
            base = 760 - facts["level"] * 480
            rw, math = base + rng.uniform(-40, 40), base + rng.uniform(-20, 60)
            for n in range(1, 5):
                day = facts["start"] + timedelta(days=21 * n)
                if day <= LAST_DAY:
                    mocks.append((student, f"Bluebook PT{n + 3}", day,
                                  int(score(rw + 15 * n)), int(score(math + 15 * n))))
            month, sittings = add_months(facts["start"], 3), rng.choice((1, 1, 2, 2, 3))
            while sittings and month <= LAST_DAY:
                if month.month in SAT_MONTHS and first_saturday(month) <= LAST_DAY:
                    officials.append((student, first_saturday(month), int(score(rw + 80)), int(score(math + 80))))
                    sittings -= 1
                month = add_months(month, 1)
        self.cur.executemany("insert into mock_results values (%s, %s, %s, %s, %s)", mocks)
        self.cur.executemany("insert into official_results values (%s, %s, %s, %s)", officials)
        self.conn.commit()

    def run(self):
        self.staff()
        self.practice_sets()
        self.timeline()
        self.practice()
        self.scores()
        for table in ("contacts", "inquiries", "students", "classes", "enrollments", "tests",
                      "attempts", "mock_results", "official_results"):
            self.cur.execute(f"select count(*) from {table}")
            print(f"{table:17}{self.cur.fetchone()[0]:>8,}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--scale", type=int, default=1)
    args = parser.parse_args()
    conn = root_connection()
    cur = conn.cursor()
    cur.execute("select count(*) from users")
    if cur.fetchone()[0]:
        raise SystemExit("The database already has data. Run scripts/setup_db.py first.")
    Generator(conn, args.scale).run()
    cur.execute("analyze table inquiries, contacts, students, enrollments, attempts, official_results")
    cur.fetchall()
    conn.close()


if __name__ == "__main__":
    main()
