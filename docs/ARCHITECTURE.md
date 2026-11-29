# System Architecture

## Architectural style

USSOS is a small monolith. One Flask app handles HTTP requests, renders pages, and updates one SQLite database for the library.

## Component interactions

```mermaid
flowchart LR
    Browser --> Routes[Flask routes]
    Routes --> Templates[Jinja templates]
    Templates --> Browser
    Routes --> DB[(SQLite)]
    Timer[No-show worker] --> DB
    DB --> Inbox[Student waitlist inbox]
```

## Data flow

1. The browser submits a booking request. Flask checks the student role, form token, room, and slot.
2. A SQLite write transaction checks existing overlaps and creates the booking if the room is free.
3. Check-in updates the booking only within its allowed window. The periodic expiry worker releases missed bookings and writes waitlist messages in the same transaction.
4. The student inbox reads messages from SQLite and displays them on the bookings page.

## ADR-01 — SQLite for the single-library prototype

USSOS needs local persistence and transactional booking without an external database. SQLite gives us both and serializes writes. If write volume or deployment grows beyond this single-instance model, reassess the storage choice.
