# Development Methodology

## Software development lifecycle

Build the prototype incrementally. Validate the booking and staff flows before documenting and containerizing the application. Track follow-up work in GitHub Issues.

## Version control

Use `main` for integrated work and short-lived `feature/`, `fix/`, and `docs/` branches for changes. Write a short commit message that describes each change. Submit pull requests to `main` for teammate review.

## Definition of done

- The change runs locally and satisfies its acceptance criteria.
- Relevant automated tests pass, and the group checks affected browser flows.
- Update run instructions or technical documentation when behavior changes.
- A teammate reviews the PR before merging.

## Testing and quality assurance

Run `python -m unittest -v` to verify booking conflicts, check-in timing, waitlist release, and staff access. Use seeded rooms and accounts for a browser smoke test. Verify the same application starts from the published Docker image.
