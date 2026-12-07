# Open questions

Status: **open** until answered. When answered, write the answer, the date and who answered, and update the affected
plan file in the same commit. The defaults are what we build with until then.

## For the client (Deans, project coordinators, Mini Project committee)

| # | Question | Default until answered | Blocks |
|---|---|---|---|
| C1 | Cover both Mini and Major from the start, or Major only? | both | Phase 2 |
| C2 | Marks per student for **every** criterion (Mini policy says individually), or only for "individual contribution" items? | every criterion per student, with "apply to all members" | Phase 4 |
| C3 | Team size for Major projects? | min 2, max 4 (setting) | Phase 2 |
| C4 | Please share Annexures I–VI (proposal, Sem 6 and Sem 7 progress formats, bank format, progress sheet, final report format). | policy §8 sections and §9 fields | Phase 3 |
| C5 | Students see each judge's marks, or totals per component with remarks? | per component (averaged) with every remark and the assessor's role | Phase 4 |
| C6 | May a mentor edit a judge's marks, or only their own supervisor marks? | only their own | Phase 4 |
| C7 | Change penalty: from the phase total or the whole project (Phase I) total? Also for member changes, as the requirement list says? | Phase I total; project/title on, members off | Phase 2 |
| C8 | Who is the "competent authority" for the final approval of a project change? | Dean of the department | Phase 2 |
| C9 | Sem 8: several outcomes add up or count once (cap 60)? Does a filed patent earn marks? | highest single outcome, cap 60; filed = 0 | Phase 4 |
| C10 | Marking bands for Mini items without bands (System design 15; CA2 20/10/5 items), and the criterion split inside each Major component? | proportional bands; our proposed split in policy-rules §1.9 | Phase 4 |
| C11 | How is a Mini project extended into a Major project, and who approves it? | committee + coordinator approval with repeat check | Phase 2 |
| C12 | Do industry/alumni mentors, TBI, CRPC and external examiners need to log in, or is recording them enough? | recorded only; external examiners get invite logins | Phase 2, 4 |
| C13 | Must the progress sheet stay in Google Sheets, or does the in-portal sheet with Excel export and print satisfy the policy? | in-portal + export + print | Phase 3 |
| C14 | Store reports and presentations in the portal, link to Moodle, or both? | both: Moodle link required, file optional | Phase 3 |
| C15 | Geocam: does the judge or the team take the photo? Campus coordinates and allowed radius per building? | judge; one campus geofence, radius 500 m | Phase 4 |
| C16 | Where does student data come from (ERP export or Excel each semester)? Who maintains sections and class coordinators? | Excel templates each semester, by department admins | Phase 1 |
| C17 | How long must records be kept after a batch graduates? | 10 years, read-only archive | Phase 5 |
| C18 | Which departments and batches go live first, and by what date? What is the first real event (Mini topic submission, Major allocation, an assessment)? | one pilot department | all phases |
| C19 | Should absent students get zero for that phase or remain "absent" (no marks) until a re-presentation is scheduled? | "absent", no marks | Phase 4 |
| C20 | Should judges be able to score teams outside their room ("Not in your room?" search, as at InnoTech26)? | off | Phase 4 |
| C21 | Change penalty: is 5/10/15% taken from the maximum (250, so 12.5/25/37.5 marks) or from the marks the student obtained? Do several changes add up? Can the total go below 0? What about a change approved in Semester 8 (the table stops at 7)? | % of the Phase I marks obtained; changes add up; never below 0; no penalty in Semester 8 | Phase 2, 4 |
| C22 | Does the penalty also apply when an admin changes a team directly, not at the students' request? (Policy §7.3 penalises changes "requested by students".) | no, unless the admin records it as made at the students' request | Phase 2 |
| C23 | May judges reject a team's whole presentation attempt? The requirement list says judges give "remarks and score only". | yes, with a required remark; coordinators can reverse it with a reason | Phase 4 |
| C24 | Semester 8: the policy's focus list includes individual contribution, but the 100-mark rubric (report 20, presentation 20, outcome 60) does not, and an outcome belongs to the team. Are all 100 marks per student? | report and presentation per student; the outcome mark is the same for every member | Phase 4 |
| C25 | A team with students from two departments: which department owns it (its phases, team code and interdisciplinary KPI credit)? | **Answered 2026-12-07 by the project owner:** the team leader's department. The leader must be a student of the team's department; the team is counted once, for that department, and its students are invited to that department's events | Phase 2, 5 |
| C26 | Is the "Dean" (Mini topic approval, assessor nomination, default competent authority) one person per department, separate from the HOD? | one Dean role per department, separate from the department admin (HOD's office) | Phase 1, 2 |

## For ITSS (network, DNS, accounts)

| # | Question | Default / fallback | Blocks |
|---|---|---|---|
| I1 | Is the kiet.edu DNS zone managed in Cloudflare? If yes, can our tunnel be given the hostnames, or can we get access to the zone? If no: a separate KIET-owned domain on Cloudflare, or port forwarding from a public IP? | — (decides deployment variant A or B) | Phase 1 |
| I2 | Approve hostnames: `projects.kiet.edu`, `projects-staging.kiet.edu`, `projects-dev.kiet.edu`, `projects-ssh.kiet.edu`. | as listed | Phase 1 |
| I3 | Can the lab network reach Cloudflare outbound on 443 and 7844 (TCP and UDP), plus ghcr.io, github.com, Ubuntu mirrors, SMTP and the backup store? Any proxy or content filter? | — | Phase 1 |
| I4 | Which static LAN IP, gateway and DNS for the server? Guaranteed not to change? | — | Phase 1 |
| I5 | Can KIET create the Google OAuth client (Web) for sign-in, or may we create one under a KIET Google Cloud project? | we create it under a KIET account | Phase 1 |
| I6 | Which account sends notification emails? Can it use the Google Workspace SMTP relay? Expected volume: a few thousand emails on publish days. | SMTP relay | Phase 1–2 |
| I7 | Who owns the GitHub organisation, Cloudflare account and Google Cloud project, so handover is clean? | KIET, with us as members | Phase 1, 5 |
| I8 | Is there an approved off-site store for encrypted backups (S3-compatible bucket or Google Drive)? | KIET Google Drive via rclone (temporary) | Phase 1 |
| I9 | Is there an existing monitoring or alerting tool KIET wants alerts in? | email + Telegram | Phase 1 |

## For the lab in charge (hardware and site)

| # | Question | Default / fallback | Blocks |
|---|---|---|---|
| L1 | Is the machine on a UPS? Can the BIOS be set to power on after a power cut? Does the UPS have USB (for clean shutdown)? | — | Phase 1 |
| L2 | Can a second disk (or a small SSD for the database) be added? The single 512 GB HDD is the biggest risk to the data. | off-site backups only | Phase 1 |
| L3 | Will the machine be excluded from lab reimaging and shutdowns, labelled, and kept physically secure? | — | Phase 1 |
| L4 | Who is the on-site contact if the machine needs a restart or a cable checked (including during scoring days)? | — | Phase 1 |
| L5 | Are there planned power or network maintenance windows? | — | Phase 1, 4 |

## Answer log

| Date | # | Answer | From | Plan files updated |
|---|---|---|---|---|
| | | | | |
