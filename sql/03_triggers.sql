-- SATrack
-- 03_triggers.sql: rules that span rows or tables
use satrack;
delimiter //

-- Inquiries ------------------------------------------------------------
create trigger trg_inquiries_bi before insert on inquiries
for each row
begin
  if new.status <> 'new' then
    signal sqlstate '45000' set message_text = 'A new inquiry must start with status new';
  end if;
end//

-- new -> consulted -> enrolled or dropped. A claimed inquiry can also go
-- new -> dropped, for a contact who never answers
create trigger trg_inquiries_bu before update on inquiries
for each row
begin
  if new.status <> old.status and not (
       (old.status = 'new'       and new.status in ('consulted', 'dropped'))
    or (old.status = 'consulted' and new.status in ('enrolled', 'dropped'))) then
    signal sqlstate '45000' set message_text = 'This status change is not allowed';
  end if;
  if new.status = 'enrolled' and old.status <> 'enrolled'
     and not exists (select 1 from students where inquiry_id = new.inquiry_id) then
    signal sqlstate '45000' set message_text = 'An inquiry is enrolled only when a student is created from it';
  end if;
  if not (new.assigned_to <=> old.assigned_to) then
    if old.status in ('enrolled', 'dropped') then
      signal sqlstate '45000' set message_text = 'A closed inquiry cannot be reassigned';
    end if;
    if new.assigned_to is not null
       and not exists (select 1 from users where user_id = new.assigned_to and is_active) then
      signal sqlstate '45000' set message_text = 'The consultant is not active';
    end if;
  end if;
end//

-- Students --------------------------------------------------------------
create trigger trg_students_bi before insert on students
for each row
begin
  if not exists (select 1 from inquiries
                 where inquiry_id = new.inquiry_id and status = 'consulted') then
    signal sqlstate '45000' set message_text = 'A student can only come from a consulted inquiry';
  end if;
end//

-- Classes ----------------------------------------------------------------
create trigger trg_classes_bi before insert on classes
for each row
begin
  if not exists (select 1 from users where user_id = new.tutor_id and is_active) then
    signal sqlstate '45000' set message_text = 'The tutor is not active';
  end if;
end//

create trigger trg_classes_bu before update on classes
for each row
begin
  if new.tutor_id <> old.tutor_id
     and not exists (select 1 from users where user_id = new.tutor_id and is_active) then
    signal sqlstate '45000' set message_text = 'The tutor is not active';
  end if;
  if new.max_size < (select count(*) from enrollments
                     where course_id = old.course_id and start_month = old.start_month
                       and section_no = old.section_no and status <> 'withdrawn') then
    signal sqlstate '45000' set message_text = 'max_size is below the number of enrolled students';
  end if;
end//

-- Enrollments -------------------------------------------------------------
-- The class row is locked first, then seats are counted with a locking read, so
-- two confirmations for the last seat are handled one after the other
create trigger trg_enrollments_bi before insert on enrollments
for each row
begin
  declare v_max, v_taken int;
  if new.status <> 'withdrawn' then
    select max_size into v_max from classes
    where course_id = new.course_id and start_month = new.start_month
      and section_no = new.section_no for update;
    select count(*) into v_taken from enrollments
    where course_id = new.course_id and start_month = new.start_month
      and section_no = new.section_no and status <> 'withdrawn' for share;
    if v_taken >= v_max then
      signal sqlstate '45000' set message_text = 'The class is full';
    end if;
  end if;
end//

create trigger trg_enrollments_bu before update on enrollments
for each row
begin
  declare v_max, v_taken int;
  if old.status = 'withdrawn' and new.status <> 'withdrawn' then
    select max_size into v_max from classes
    where course_id = new.course_id and start_month = new.start_month
      and section_no = new.section_no for update;
    select count(*) into v_taken from enrollments
    where course_id = new.course_id and start_month = new.start_month
      and section_no = new.section_no and status <> 'withdrawn' for share;
    if v_taken >= v_max then
      signal sqlstate '45000' set message_text = 'The class is full';
    end if;
  end if;
end//

-- A student is active while studying in at least one class, otherwise alumni
create trigger trg_enrollments_ai after insert on enrollments
for each row
begin
  update students
  set status = if(exists (select 1 from enrollments
                          where student_id = new.student_id and status = 'studying'),
                  'active', 'alumni')
  where student_id = new.student_id;
end//

create trigger trg_enrollments_au after update on enrollments
for each row
begin
  if new.status <> old.status then
    update students
    set status = if(exists (select 1 from enrollments
                            where student_id = new.student_id and status = 'studying'),
                    'active', 'alumni')
    where student_id = new.student_id;
  end if;
end//

-- Practice ------------------------------------------------------------------
create trigger trg_attempts_bi before insert on attempts
for each row
begin
  if new.wrong_count > (select num_questions from tests where test_id = new.test_id) then
    signal sqlstate '45000' set message_text = 'wrong_count is above the number of questions';
  end if;
end//

create trigger trg_attempts_bu before update on attempts
for each row
begin
  if new.wrong_count > (select num_questions from tests where test_id = new.test_id) then
    signal sqlstate '45000' set message_text = 'wrong_count is above the number of questions';
  end if;
end//

create trigger trg_tests_bu before update on tests
for each row
begin
  if (new.num_questions <> old.num_questions or new.type_id <> old.type_id)
     and exists (select 1 from attempts where test_id = old.test_id) then
    signal sqlstate '45000' set message_text = 'This set has attempts, so its type and size are locked';
  end if;
end//

-- Staff roles and phone numbers -----------------------------------------------
create trigger trg_users_bu before update on users
for each row
begin
  if old.is_admin and not new.is_admin then
    signal sqlstate '45000' set message_text = 'Roles are not removed; deactivate the account instead';
  end if;
end//

create trigger trg_tutors_bd before delete on tutors
for each row
begin
  signal sqlstate '45000' set message_text = 'Roles are not removed; deactivate the account instead';
end//

create trigger trg_consultants_bd before delete on consultants
for each row
begin
  signal sqlstate '45000' set message_text = 'Roles are not removed; deactivate the account instead';
end//

create trigger trg_contact_phones_bd before delete on contact_phones
for each row
begin
  if (select count(*) from contact_phones where contact_id = old.contact_id) <= 1 then
    signal sqlstate '45000' set message_text = 'A contact must keep at least one phone number';
  end if;
end//

delimiter ;
