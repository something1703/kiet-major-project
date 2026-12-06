# Load tests (Phase 5 step 4)

Four k6 scenarios against **staging on the lab server** (same hardware as production). Never run them against
production: the fixture refuses to build there, and without its tokens the scripts have nothing to sign in with.

| Script | Scenario | Target |
|---|---|---|
| `results.js` | 2,000 students open their results within 10 minutes of publishing | p95 < 500 ms, no errors |
| `marking.js` | 300 judges save a mark every 10 s for 30 minutes | p95 < 500 ms, no errors |
| `uploads.js` | 500 uploads of 10 MB over an hour | no errors; p95 server wait < 2 s once the file has arrived |
| `people.js` | admins page, filter and search 10,000 people | p95 < 500 ms, no errors |

Watch CPU (< 70%) and memory on the server while each runs (`kpp status`, `docker stats`), and check slow queries in
`pg_stat_statements` afterwards.

## Running
1. Build the data on staging, in the worker container (same image, same database), pointed at the live API colour
   (`kpp status` shows whether it is blue or green):

       docker compose exec worker python -m app.load_fixture --api http://api-blue:8000 --out /tmp/load.json
       docker compose cp worker:/tmp/load.json load/fixture.json
       docker compose exec worker rm /tmp/load.json

   It creates one department named `L…` with 2,000 students in 500 teams, 300 judges in 100 panels, a published phase,
   an open phase with an upload slot, and 10,000 people in all. Sizes: `--students`, `--judges`, `--people`.
2. Run each script from a machine on the campus network:

       BASE=https://projects-staging.kiet.edu k6 run load/results.js
       k6 run load/marking.js          # DURATION=5m for a short run
       k6 run load/uploads.js          # MB=10 DURATION=1h
       k6 run load/people.js

3. **Delete `load/fixture.json` afterwards.** It holds session tokens for the fake people (students for 30 days,
   staff for 8 hours). `load/*.json` is in `.gitignore`.

Results are not filled in on the published phase (marks are never invented, even fake ones), so students see their
results as awaiting marks. That reads the same tables and does the same work per request.
