"""Activity 3: business rules in the triggers and stored procedures."""
import json
from datetime import date

import pytest

from conftest import KEY, PASSWORD, inquiry, person


def enrolled(db, *people, phone=None, user=None):
    """Create an inquiry, take it to enrolled and return the new student ids."""
    user = user or db.w.kp
    number = phone or "09" + str(10000000 + db.one("select count(*) from inquiries"))
    item = inquiry(db, number)
    db.call("sp_claim_inquiry", item, user)
    db.call("sp_set_inquiry_status", item, user, "consulted")
    db.call("sp_enroll_inquiry", item, user, json.dumps(people or [person(db)]), date.today())
    return [r[0] for r in db.run("select student_id from students where inquiry_id = %s order by 1", (item,))]


def status(db, item):
    return db.one("select status from inquiries where inquiry_id = %s", (item,))


# Accounts ---------------------------------------------------------------------

def test_user_needs_a_role_and_a_password(db):
    db.fails("at least one role", db.call, "sp_create_user", "x_user", PASSWORD, False, None, None, 0)
    db.fails("8 characters", db.call, "sp_create_user", "x_user", "short", True, None, None, 0)
    assert db.one("select count(*) from users") == 4


def test_failed_user_creation_leaves_nothing_behind(db):
    db.fails("truncated", db.call, "sp_create_user", "x_user", PASSWORD, False, "physics", None, 0)
    assert db.one("select count(*) from users where username = 'x_user'") == 0


def test_roles_cannot_be_removed(db):
    db.fails("not removed", db.run, "delete from tutors where user_id = %s", (db.w.ha,))
    db.fails("not removed", db.run, "delete from consultants where user_id = %s", (db.w.minh,))
    db.fails("not removed", db.run, "update users set is_admin = false where user_id = %s", (db.w.admin,))


def test_deactivation_rules(db):
    db.call("sp_claim_inquiry", db.w.inquiry, db.w.minh)
    db.fails("open inquiries first", db.call, "sp_set_user_active", db.w.minh, False)
    db.call("sp_assign_inquiry", db.w.inquiry, db.w.kp)
    db.call("sp_set_user_active", db.w.minh, False)
    db.fails("active consultant", db.call, "sp_assign_inquiry", db.w.inquiry, db.w.minh)
    db.fails("one active admin", db.call, "sp_set_user_active", db.w.admin, False)
    db.call("sp_set_user_active", db.w.ha, False)
    db.fails("tutor is not active", db.run, "insert into classes values (3, '2026-05-01', 1, %s, 5)", (db.w.ha,))


# Contacts and phone numbers -------------------------------------------------------

@pytest.mark.parametrize("typed", ["+84 912 345 678", "0912.345.678", "912345678", "(091) 234-5678"])
def test_same_number_reuses_the_contact(db, typed):
    second = inquiry(db, typed, None)
    assert db.one("select count(*) from contacts") == 1
    assert db.one("select contact_id from inquiries where inquiry_id = %s", (second,)) == 1
    assert db.one("select count(*) from contact_phones") == 1


def test_phone_rules(db):
    db.fails("10 digits", inquiry, db, "12345")
    db.fails("needs a name", inquiry, db, "0987654321", " ")
    other = inquiry(db, "0987654321", "Trần Văn Bình")
    contact = db.one("select contact_id from inquiries where inquiry_id = %s", (other,))
    db.fails("already belongs", db.call, "sp_add_phone", contact, "+84912345678", KEY)
    db.fails("at least one phone", db.run, "delete from contact_phones where contact_id = %s", (contact,))
    db.call("sp_add_phone", contact, "0911111111", KEY)
    db.run("delete from contact_phones where contact_id = %s limit 1", (contact,))


def test_phone_and_email_are_encrypted(db):
    phone, email = db.run("""select phone_enc, email_enc from contacts join contact_phones using (contact_id)""")[0]
    assert b"0912345678" not in bytes(phone) and b"lan@" not in bytes(email)
    assert db.one("select cast(aes_decrypt(phone_enc, %s) as char) from contact_phones", (KEY,)) == "0912345678"


# Inquiries --------------------------------------------------------------------------

def test_status_moves_forward_only(db):
    item, user = db.w.inquiry, db.w.kp
    db.fails("Only the consultant", db.call, "sp_set_inquiry_status", item, user, "consulted")
    db.call("sp_claim_inquiry", item, user)
    db.fails("not allowed", db.run, "update inquiries set status = 'enrolled' where inquiry_id = %s", (item,))
    db.call("sp_set_inquiry_status", item, user, "consulted")
    db.fails("only when a student", db.run, "update inquiries set status = 'enrolled' where inquiry_id = %s", (item,))
    db.fails("consulted or dropped", db.call, "sp_set_inquiry_status", item, user, "enrolled")
    db.fails("not allowed", db.run, "update inquiries set status = 'new' where inquiry_id = %s", (item,))
    db.call("sp_set_inquiry_status", item, user, "dropped")
    db.fails("not allowed", db.call, "sp_set_inquiry_status", item, user, "consulted")
    db.fails("open inquiry", db.call, "sp_assign_inquiry", item, db.w.minh)


def test_contact_who_never_answers_can_be_dropped(db):
    db.call("sp_claim_inquiry", db.w.inquiry, db.w.kp)
    db.call("sp_set_inquiry_status", db.w.inquiry, db.w.kp, "dropped")
    assert status(db, db.w.inquiry) == "dropped"


def test_claim_rules(db):
    db.call("sp_claim_inquiry", db.w.inquiry, db.w.kp)
    db.fails("no longer in the queue", db.call, "sp_claim_inquiry", db.w.inquiry, db.w.minh)
    db.fails("active consultant", db.call, "sp_claim_inquiry", inquiry(db, "0900000001"), db.w.ha)
    db.fails("Only the consultant", db.call, "sp_set_inquiry_status", db.w.inquiry, db.w.minh, "consulted")
    for n in (2, 3):
        db.call("sp_claim_inquiry", inquiry(db, f"090000000{n}"), db.w.minh)
    extra = inquiry(db, "0900000004")
    db.fails("maximum number", db.call, "sp_claim_inquiry", extra, db.w.minh)
    db.fails("maximum number", db.call, "sp_assign_inquiry", extra, db.w.minh)


def test_delete_inquiry(db):
    second = inquiry(db, "0912345678")
    db.call("sp_delete_inquiry", second)
    assert db.one("select count(*) from contacts") == 1
    db.call("sp_delete_inquiry", db.w.inquiry)
    assert db.one("select count(*) from contacts") == 0
    assert db.one("select count(*) from contact_phones") == 0
    student, = enrolled(db)
    db.fails("led to a student", db.call, "sp_delete_inquiry",
             db.one("select inquiry_id from students where student_id = %s", (student,)))


# Enrollment ----------------------------------------------------------------------------

def test_siblings_enroll_together(db):
    a, b = enrolled(db, person(db, "An"), person(db, "Bảo", course=4))
    assert db.one("select status from inquiries order by inquiry_id desc limit 1") == "enrolled"
    assert db.one("select count(*) from enrollments where student_id in (%s, %s)", (a, b)) == 2


def test_enrollment_is_all_or_nothing(db):
    enrolled(db, person(db, course=4))                     # the private class is now full
    item = inquiry(db, "0977777777")
    db.call("sp_claim_inquiry", item, db.w.kp)
    db.call("sp_set_inquiry_status", item, db.w.kp, "consulted")
    people = json.dumps([person(db, "An"), person(db, "Bảo", course=4)])
    db.fails("class is full", db.call, "sp_enroll_inquiry", item, db.w.kp, people, date.today())
    assert db.one("select count(*) from students") == 1 and status(db, item) == "consulted"


def test_enrollment_needs_a_consulted_inquiry(db):
    data = json.dumps([person(db)])
    db.fails("consulted inquiry", db.call, "sp_enroll_inquiry", db.w.inquiry, db.w.kp, data, date.today())
    db.fails("at least one student", db.call, "sp_enroll_inquiry", db.w.inquiry, db.w.kp, "[]", date.today())
    db.fails("consulted inquiry", db.run,
             "insert into students (inquiry_id, full_name, grad_year) values (%s, 'X', 2028)", (db.w.inquiry,))


def test_two_private_classes_in_one_month(db):
    db.run("insert into classes values (4, %s, 2, %s, 1)", (db.w.month, db.w.kp))
    enrolled(db, person(db, "An", course=4), person(db, "Bảo", course=4, section=2))
    assert db.one("select sum(seats_left) from v_class_roster where course_id = 4") == 0


def test_capacity(db):
    a, b = enrolled(db, person(db, "An"), person(db, "Bảo"))
    c, = enrolled(db, person(db, "Chi", course=4))
    slot = (1, db.w.month, 1)
    db.fails("class is full", db.call, "sp_enroll_existing", c, *slot, date.today())
    db.fails("max_size is below", db.run, "update classes set max_size = 1 where course_id = 1")
    db.call("sp_withdraw_student", a, *slot)
    db.call("sp_enroll_existing", c, *slot, date.today())
    db.fails("class is full", db.call, "sp_enroll_existing", a, *slot, date.today())
    db.fails("already in this class", db.call, "sp_enroll_existing", b, *slot, date.today())


def test_student_status_follows_the_classes(db):
    student, = enrolled(db)
    slot = (1, db.w.month, 1)
    read = lambda: db.one("select status from students where student_id = %s", (student,))  # noqa: E731
    assert read() == "active"
    db.call("sp_enroll_existing", student, 4, db.w.month, 1, date.today())
    db.call("sp_complete_class", *slot)
    assert read() == "active"                              # still in the other class
    db.call("sp_complete_class", 4, db.w.month, 1)
    assert read() == "alumni"
    before = db.one("select count(*) from inquiries")
    db.run("insert into classes values (2, %s, 1, %s, 5)", (db.w.month, db.w.kp))
    db.call("sp_enroll_existing", student, 2, db.w.month, 1, date.today())
    assert read() == "active" and db.one("select count(*) from inquiries") == before


def test_class_cannot_end_before_it_starts(db):
    db.run("insert into classes values (2, '2099-01-01', 1, %s, 5)", (db.w.kp,))
    enrolled(db, person(db, course=2, start_month="2099-01-01"))
    db.fails("not started", db.call, "sp_complete_class", 2, date(2099, 1, 1), 1)


# Practice and reports ---------------------------------------------------------------------

def test_used_practice_set_is_locked(db):
    student, = enrolled(db)
    db.run("update tests set num_questions = 12 where test_id = 1")
    db.run("insert into attempts values (%s, 1, '2026-12-01', 4)", (student,))
    db.fails("locked", db.run, "update tests set num_questions = 3 where test_id = 1")
    db.fails("above the number", db.run, "update attempts set wrong_count = 13")
    db.run("update tests set test_name = 'WIC drill one' where test_id = 1")


def test_progress_view(db):
    student, = enrolled(db)
    db.run("insert into tests (type_id, test_name, num_questions) values (1, 'WIC drill 2', 8)")
    db.run("""insert into attempts values (%s, 1, '2026-12-01', 4), (%s, 3, '2026-12-08', 1),
              (%s, 2, '2026-12-09', 5)""", (student,) * 3)
    found = db.run("select error_rate, change_from_prev from v_type_progress order by taken_on")
    assert [tuple(None if v is None else float(v) for v in r) for r in found] == [(0.4, None), (0.125, -0.275)]
    assert db.run("select type_name, drills, weakness_rank from v_type_weakness") == [("Words in Context", 2, 1)]


def test_hall_of_fame(db):
    a, b = enrolled(db, person(db, "An"), person(db, "Bảo", hof_consent=0))
    db.run("""insert into official_results values (%s, '2026-10-03', 720, 770), (%s, '2026-12-05', 750, 760),
              (%s, '2026-12-05', 800, 800)""", (a, a, b))
    assert db.run("select * from v_hall_of_fame") == [("An", 750, 770, 1520, date(2026, 12, 1))]


def test_channel_views(db):
    enrolled(db)
    db.run("update inquiries set channel_id = 5 where inquiry_id = %s", (db.w.inquiry,))
    rates = dict(db.run("select channel_name, conversion_pct from v_channel_conversion"))
    assert float(rates["Facebook Ads"]) == 100 and float(rates["Referral"]) == 0 and rates["TikTok Ads"] is None
    assert db.run("select * from v_channel_course_sales") == [("Facebook Ads", "SAT Foundation", 1)]
    assert db.one("select sum(inquiries) from v_inquiry_stats where grain = 'year'") == 2
    assert db.run("select new_students, running_total from v_new_students_monthly") == [(1, 1)]
