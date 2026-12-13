# Static and Dynamic Code Analysis

## Static code analysis

**Tools and method:** Ruff 0.17.7 was run on the Python application and test
modules with `ruff check --select E4,E7,E9,F,I app.py test_app.py`. Python's
built-in `compileall` was also run to check module syntax. A manual source
review covered the application routes, SQLite operations, request validation,
session and role checks, CSRF handling, and rendered templates.

**Files examined:** `app.py`, `test_app.py`, `templates/base.html`,
`templates/home.html`, `templates/bookings.html`, `templates/staff.html`,
`static/style.css`, `requirements.txt`, and `Dockerfile`.

**Findings and corrections:** Ruff initially reported one import-ordering
finding (`I001`) in `app.py`; the imports were organized and the check passed
after correction. No other Ruff findings or functional defects were identified
in the reviewed files. `compileall` completed successfully.

Run the checks from the repository root after installing development
dependencies:

```sh
python -m pip install -r requirements-dev.txt
python -m ruff check --select E4,E7,E9,F,I app.py test_app.py
python -m compileall -q app.py test_app.py
```

## Dynamic code analysis

**Environment:** Python 3.14.10 and Flask 3.1.3, using `unittest`, Flask's
test client, a temporary SQLite database per test, and a fixed test clock. The
expiry worker is disabled in tests so time-dependent behavior is deterministic.

**Tests and evidence:** `python -m unittest -v` passed all five tests:

- `test_overlap_and_room_availability` verifies a booking blocks another
  student for the same room and time while a different room remains bookable.
- `test_check_in_window_and_ownership` verifies the check-in time boundary,
  rejects another student's check-in, and accepts the owner's check-in.
- `test_no_show_notifies_once_and_slot_can_be_rebooked` verifies expiry,
  one-time waitlist notification, rejection of a released booking's check-in,
  and successful rebooking.
- `test_staff_permissions_and_room_management` verifies student access is
  denied, staff can manage rooms, and staff can view reservations.
- `test_invalid_date_and_missing_csrf_are_rejected` verifies malformed date
  input and a POST without a valid CSRF token return HTTP 400.

These are application-level request and database tests; no browser-based
usability test or Docker-container runtime test was performed.
