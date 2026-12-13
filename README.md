# University Study Space Optimization System

USSOS is a SEG4105 prototype for one university library. Students book study rooms, check in within 15 minutes, and receive waitlist messages in a demo inbox. Staff can manage rooms and view bookings.

## Run locally

From the project directory, use Python 3.12 or later.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m flask --app app seed
python -m flask --app app run --port 5058
```

Open http://127.0.0.1:5058. Demo accounts are `alex@example.test`, `sam@example.test`, and `staff@example.test`. Their password is `demo-study`.

Run the automated tests with `python -m unittest -v`.

USSOS uses one-hour slots in Eastern time. When the room becomes available after a no-show, a student can book the remainder of the slot and check in within 15 minutes of rebooking or by the slot end, whichever comes first.

## Documentation

- [Software Components](docs/COMPONENTS.md)
- [System Architecture](docs/ARCHITECTURE.md)
- [Development Methodology](docs/METHODOLOGY.md)
- [Static and Dynamic Analysis Report](docs/ANALYSIS.md)

## Run with Docker

```sh
docker build -t ussos:1.0 .
docker run --rm -d --name ussos-demo -p 127.0.0.1:8080:8080 ussos:1.0
docker exec ussos-demo python -m flask --app app seed
```

Open http://127.0.0.1:8080 and sign in with a demo account. Stop the container with `docker stop ussos-demo`.
