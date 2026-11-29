# Software Components

| Component | Path | Responsibility | Dependencies |
| --- | --- | --- | --- |
| Web application | `app.py` | Sign-in, role checks, booking, waitlist, and staff routes | Flask, Werkzeug |
| Storage and expiry | `app.py` | SQLite schema, availability checks, no-show expiry, and notification outbox | Python sqlite3, background thread |
| User interface | `templates/`, `static/style.css` | Availability calendar, check-in, inbox, and staff dashboard | Jinja, HTML, CSS |
| Automated tests | `test_app.py` | Exercises booking rules, waitlist delivery, and role checks | unittest, Flask test client, temporary SQLite |
| Dependencies | `requirements.txt` | Declares the web runtime and container server | Flask, Gunicorn |

## External interfaces

Inputs are browser forms, a date query parameter, and the Flask seed command. Outputs are HTML pages, session cookies, SQLite changes, and waitlist messages displayed in the student inbox.
