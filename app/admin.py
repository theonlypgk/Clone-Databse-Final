"""Admin pages: reports, inquiry assignment, classes, lists and accounts."""
from datetime import date

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from . import db
from .auth import role_required

bp = Blueprint("admin", __name__, url_prefix="/admin")

# Simple lists that share one page: table, id column, editable columns and their choices
LISTS = {
    "channels": ("Channels", "channels", "channel_id",
                 {"channel_name": None, "channel_type": ("paid", "organic", "referral")}),
    "courses": ("Courses", "courses", "course_id",
                {"course_name": None, "level": ("foundation", "advanced", "all levels")}),
    "question-types": ("Question types", "question_types", "type_id",
                       {"section": ("rw", "math"), "type_name": None, "category": ("single", "group")}),
}


@bp.get("/dashboard")
@role_required("admin")
def dashboard():
    grain = request.args.get("grain") if request.args.get("grain") in ("day", "month", "year") else "month"
    last = db.row("admin", "select max(inquired_on) as d from inquiries")["d"] or date.today()
    span = {"day": last.toordinal() - 29, "month": date(last.year - 1, last.month, 1).toordinal(), "year": 1}[grain]
    stats = db.rows("admin", """select * from v_inquiry_stats where grain = %s and period_start >= %s
                                order by period_start, channel_name""", (grain, date.fromordinal(span)))
    pattern = {"day": "%d %b", "month": "%b %Y", "year": "%Y"}[grain]
    periods = sorted({r["period_start"] for r in stats})
    names = sorted({r["channel_name"] for r in stats})
    lookup = {(r["period_start"], r["channel_name"]): r["inquiries"] for r in stats}
    sales = db.rows("admin", "select * from v_channel_course_sales")
    courses = sorted({r["course_name"] for r in sales})
    table = {}
    for r in sales:
        table.setdefault(r["channel_name"], {})[r["course_name"]] = r["enrollments"]
    growth = db.rows("admin", "select * from v_new_students_monthly order by month_start")
    conversion = db.rows("admin", "select * from v_channel_conversion order by conversion_pct desc")
    return render_template(
        "admin/dashboard.html", grain=grain, conversion=conversion, courses=courses, sales=table,
        totals=db.row("admin", """
            select (select count(*) from inquiries) as inquiries,
                   (select count(*) from students) as students,
                   (select count(*) from students where status = 'active') as active,
                   (select count(*) from inquiries where status = 'new' and assigned_to is null) as queue"""),
        charts={
            "inquiries": {"labels": [p.strftime(pattern) for p in periods],
                          "series": [{"label": n, "data": [lookup.get((p, n), 0) for p in periods]} for n in names]},
            "conversion": {"labels": [r["channel_name"] for r in conversion],
                           "values": [float(r["conversion_pct"] or 0) for r in conversion]},
            "growth": {"labels": [r["month_start"].strftime("%b %Y") for r in growth],
                       "new": [r["new_students"] for r in growth],
                       "total": [int(r["running_total"]) for r in growth]}})


@bp.route("/inquiries", methods=["GET", "POST"])
@role_required("admin")
def inquiries():
    if request.method == "POST":
        db.call("admin", "sp_assign_inquiry", db.number(request.form, "inquiry_id", "Inquiry", 1, 2**31 - 1),
                db.number(request.form, "user_id", "Consultant", 1, 2**31 - 1))
        flash("Inquiry assigned.", "success")
        return redirect(url_for(".inquiries"))
    return render_template(
        "admin/inquiries.html",
        inquiries=db.rows("admin", """
            select i.*, c.full_name, ch.channel_name, s.username as consultant,
                   datediff(curdate(), i.inquired_on) as age
            from inquiries i
            join contacts c  on c.contact_id  = i.contact_id
            join channels ch on ch.channel_id = i.channel_id
            left join v_staff s on s.user_id  = i.assigned_to
            where i.status in ('new', 'consulted')
            order by i.assigned_to is not null, i.inquired_on, i.inquiry_id"""),
        staff=db.rows("admin", """
            select s.user_id, s.username, s.max_open_inquiries, count(i.inquiry_id) as open_now
            from v_staff s
            left join inquiries i on i.assigned_to = s.user_id and i.status in ('new', 'consulted')
            where s.is_consultant and s.is_active
            group by s.user_id, s.username, s.max_open_inquiries order by s.username"""))


@bp.route("/classes", methods=["GET", "POST"])
@role_required("admin")
def classes():
    if request.method == "POST":
        form, action = request.form, request.form.get("action")
        try:
            month = date.fromisoformat((form.get("start_month") or "")[:7] + "-01")
        except ValueError:
            raise db.InputError("Choose a start month.") from None
        slot = (db.number(form, "course_id", "Course", 1, 32767), month,
                db.number(form, "section_no", "Section", 1, 99))
        if action == "complete":
            db.call("admin", "sp_complete_class", *slot)
            flash("Class completed. Students with no other class are now alumni.", "success")
        elif action == "delete":
            db.execute("admin", "delete from classes where course_id = %s and start_month = %s and section_no = %s", slot)
            flash("Class deleted.", "success")
        else:
            values = (db.number(form, "tutor_id", "Tutor", 1, 2**31 - 1), db.number(form, "max_size", "Seats", 1, 30))
            if action == "edit":
                db.execute("admin", """update classes set tutor_id = %s, max_size = %s
                                       where course_id = %s and start_month = %s and section_no = %s""", (*values, *slot))
            else:
                db.execute("admin", """insert into classes (tutor_id, max_size, course_id, start_month, section_no)
                                       values (%s, %s, %s, %s, %s)""", (*values, *slot))
            flash("Class saved.", "success")
        return redirect(url_for(".classes", **request.args))
    course = request.args.get("course", type=int)
    return render_template(
        "admin/classes.html", course=course,
        classes=db.rows("admin", """
            select r.*, (select count(*) from enrollments e where e.course_id = r.course_id
                         and e.start_month = r.start_month and e.section_no = r.section_no
                         and e.status = 'studying') as studying
            from v_class_roster r where %s is null or r.course_id = %s
            order by r.start_month desc, r.course_name, r.section_no limit 60""", (course, course)),
        courses=db.rows("admin", "select * from courses order by course_name"),
        tutors=db.rows("admin", "select user_id, username, subject, is_active from v_staff where is_tutor order by username"))


@bp.route("/lists/<name>", methods=["GET", "POST"])
@role_required("admin")
def lists(name):
    if name not in LISTS:
        abort(404)
    title, table, id_column, columns = LISTS[name]
    if request.method == "POST":
        form, action = request.form, request.form.get("action")
        if action == "delete":
            db.execute("admin", f"delete from {table} where {id_column} = %s", (db.number(form, "id", "Item", 1, 32767),))
            flash("Deleted.", "success")
        else:
            values = [db.text(form, c, c.replace("_", " ").capitalize(), limit=60 if table == "channels" else 80)
                      for c in columns]
            if action == "edit":
                assignments = ", ".join(f"{c} = %s" for c in columns)
                db.execute("admin", f"update {table} set {assignments} where {id_column} = %s",
                           (*values, db.number(form, "id", "Item", 1, 32767)))
            else:
                marks = ", ".join(["%s"] * len(columns))
                db.execute("admin", f"insert into {table} ({', '.join(columns)}) values ({marks})", values)
            flash("Saved.", "success")
        return redirect(url_for(".lists", name=name))
    return render_template("admin/lists.html", title=title, columns=columns, id_column=id_column, name=name,
                           items=db.rows("admin", f"select * from {table} order by {id_column}"))


@bp.route("/users", methods=["GET", "POST"])
@role_required("admin")
def users():
    if request.method == "POST":
        form, action = request.form, request.form.get("action")
        if action == "create":
            db.call("admin", "sp_create_user", db.text(form, "username", "Username", limit=40),
                    form.get("password", ""), "is_admin" in form, form.get("subject") or None,
                    db.number(form, "max_open", "Open inquiries", 1, 50) if "is_consultant" in form else None, 0)
            flash("Account created.", "success")
        else:
            user_id = db.number(form, "user_id", "User", 1, 2**31 - 1)
            if action in ("activate", "deactivate"):
                db.call("admin", "sp_set_user_active", user_id, action == "activate")
                flash(f"Account {action}d.", "success")
            elif action == "password":
                db.call("admin", "sp_set_password", user_id, form.get("password", ""))
                flash("Password changed.", "success")
            elif action == "add-tutor":
                db.execute("admin", "insert into tutors (user_id, subject) values (%s, %s)", (user_id, form.get("subject")))
                flash("Tutor role added.", "success")
            elif action == "consultant":
                db.execute("admin", """insert into consultants (user_id, max_open_inquiries) values (%s, %s) as new
                                       on duplicate key update max_open_inquiries = new.max_open_inquiries""",
                           (user_id, db.number(form, "max_open", "Open inquiries", 1, 50)))
                flash("Consultant role saved.", "success")
            else:
                abort(400)
        return redirect(url_for(".users"))
    return render_template("admin/users.html", users=db.rows("admin", "select * from v_staff order by is_active desc, username"))
