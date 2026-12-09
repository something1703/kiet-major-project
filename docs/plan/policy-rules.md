# Policy rules, as the code must follow them

Every number here is **seed data** for the settings tables (`programme_run`, `phase_template`, `component`,
`criterion`, `band`, `penalty_rule`, `outcome_rule`), editable by a super admin. Items marked **[Q#]** depend on an open question;
the value shown is the default we build with until it is answered.

## 1. Major Project (Major Project Policy, B.Tech Final Year)

### 1.1 Lifecycle and timing
| Stage | When | Policy |
|---|---|---|
| Ideas into the Project Bank | Before Semester 5 | §6, §14 |
| Allocation | Semester 5 | §7.1, §15.1 |
| Proposal approved before substantive work | Semester 5 | §8 |
| First assessment | End of Semester 5 | §10.1 |
| Development, continuous monitoring | Semester 6 | §9 |
| Second assessment | End of Semester 6 | §10.1 |
| Capstone execution, final Phase I assessment | Semester 7 | §10.1 |
| Outcome development, Phase II assessment | Semester 8 | §10.2 |

### 1.2 Project Bank
- Fields (§6.10): project ID, title, department, source, category, problem statement, specialisation/domain, domain
  expert faculty, required skills/technologies, industry/alumni mentor, interdisciplinary (yes/no), participating
  departments, SDG mapping, expected outcome.
- Sources: Faculty, TBI, CRPC, Student, Societal-SDG, Interdisciplinary, Alumni, Consultancy.
- Categories (§6): Research-oriented, Consultancy, Industry-Alumni, Industry-Sponsored, Innovation & Technology,
  Entrepreneurship/Start-up, Product/Prototype, Interdisciplinary, SIH/Hackathon.
- Tags (§6.10): Faculty Research, Consultancy, Industry-Alumni, TBI-Suggested, CRPC/Industry-Suggested, Student-Proposed,
  Interdisciplinary, SDG-Based. Many per entry.
- Entries from TBI, CRPC and other outside sources need **technical review by the department** before inclusion (§6).
- Student-proposed entries need approval by the Department Project Committee (§6.6).
- Repeated projects: **none** without substantial academic justification and approval (§15.2). → similarity check
  against every earlier bank entry and team title, warning at similarity ≥ 0.6 (pg_trgm; setting
  `bank.similarity_threshold`), override needs a reason.

### 1.3 Interdisciplinary (§6.7)
- At least **30%** of each department's projects. Shown as a KPI per department and batch.
- Types: `inter_dept_students` (team spans ≥ 2 departments), `cross_dept_cosupervisor` (co-supervisor from another
  department, contribution described in the proposal), `cross_dept_adoption` (project proposed by another department,
  with real integration).
- "Mere adoption of a title or participation of a faculty member from another department shall not qualify" → the type is
  **claimed** by the team or department and **confirmed** by the coordinator; only confirmed ones count.

### 1.4 SDG and outcomes (§6.8, §6.9)
- SDG mapping: one or more of the 17 SDGs, or "Not applicable", with the chain SDG → Problem → Solution → Impact.
- Expected tangible outcome required at proposal: Research (publication, novel findings, novel method/model, further
  research), IP (patent, copyright, design registration, other), Product/Technology (prototype, product,
  software/system demonstrator, industry-ready solution, technology transfer), Entrepreneurship (proof of concept,
  start-up prototype, commercialisation opportunity, venture).
- Reviewed in Semesters 6 and 7; evidence submitted with final documentation (§9.1).

### 1.5 Team and supervision
- Team size: **not stated** → setting per batch, default min 2, max 4 **[C3]**.
- One primary supervisor; optional co-supervisor (§11.4.1). Industry/alumni mentor optional, no login **[C12]**.

### 1.6 Change of project (§7.3, §15.3)
- Approval chain, in order: student written justification → supervisor recommendation → department project coordinator /
  HOD recommendation → competent authority approval **[C8: who]**.
- Penalty on project assessment marks by semester in which the change is **approved**:

| Semester | Penalty |
|---|---|
| 5 | 5% |
| 6 | 10% |
| 7 | 15% |

- Exemption: circumstances beyond the students' control, granted by the competent authority, with a reason.
- Base: deducted from the Phase I total as its own line **[C7]**: the percentage of the Phase I marks the student
  obtained, several changes adding up, never below 0, nothing for a change approved in Semester 8 **[C21]**. Direct admin
  changes carry no penalty unless made at the students' request **[C22]**. Applies to project or title changes; the client
  also asked for member changes → separate switch, default **on** for project/title, **off** for members until C7.
- Super admin switch: penalties on/off per programme and batch.

### 1.7 Proposal (§8): 15 required sections
1 Project title · 2 Problem statement · 3 Background and motivation · 4 Literature review · 5 Research/technical gap ·
6 Objectives · 7 Proposed methodology · 8 Technologies/tools · 9 Project plan and milestones · 10 Expected contribution ·
11 SDG mapping · 12 Course Outcome mapping · 13 Expected tangible outcome · 14 Resource requirements ·
15 Roles and responsibilities of group members.
Approved by the supervisor, then the department. Exact form waits for Annexure I **[C4]**.

### 1.8 Progress monitoring (§9)
- One progress sheet per team; supervisor edits after each review; students view only.
- Entry fields: date, members present, work reviewed, progress, guidance given, targets set, action taken on previous
  targets, remarks, next review date. Final layout waits for Annexure V **[C4]**.
- Printable copy for the supervisor's hard-copy file (signature lines). Excel export compatible with Google Sheets **[C13]**.
- KPI: every team has a progress entry at least every N weeks (default 2, setting).

### 1.9 Assessment, Phase I (§10.1), 5 credits, 250 marks

| Phase | Presentation (panel) | Supervisor | Total | Weight |
|---|---|---|---|---|
| Sem 5 | 40 (was 30; see below) | 10 (was 20) | 50 | 20% |
| Sem 6 | 30 | 20 | 50 | 20% |
| Sem 7 | 100 | 50 | 150 | 60% |

Focus areas (become the default criteria; the exact split inside each component is a setting until the client gives
criterion-level marks **[C10]**):
- Sem 5: synopsis, problem identification, significance, literature review, gap, objectives, methodology, feasibility,
  project planning, SDG mapping.
- Sem 6: progress against milestones, technical development, initial implementation, experimentation, prototype,
  research progress, documentation, individual contribution.
- Sem 7: final implementation, technical quality, testing and validation, results, innovation and novelty, individual
  contribution, documentation, presentation and viva, achievement of objectives, tangible outcome.

Sem 5, the department's split (9 Dec 2026, answers C10 for Sem 5; template `major_s5` version 2, migration 0022). The
total stays 50, but the panel now has 40 and the supervisor 10, not the 30/20 in the table above:
- Sem 5 presentation (panel) 40 = Synopsis 10 · Innovation and novelty 10 · Background study and feasibility 10 ·
  Presentation 10. Supervisor (guide) 10 = Guide marks 10.
- Version 1 (kept for the record): presentation 30 = Problem & significance 6 · Literature & gap 6 · Objectives &
  methodology 6 · Feasibility & planning 6 · SDG & presentation 6; supervisor 20 = Synopsis quality 10 · Individual
  contribution 10. A phase that already has marks keeps the rubric it was marked against.

Our proposed criterion split for Sem 6 and 7 (**not in the policy**; seed data only, editable, to be confirmed with C10):
- Sem 6 presentation 30 = Milestones 6 · Technical development 6 · Implementation/prototype 6 · Experimentation/research
  6 · Presentation & viva 6. Supervisor 20 = Documentation 10 · Individual contribution 10.
- Sem 7 presentation 100 = Final implementation 20 · Technical quality 15 · Testing & validation 15 · Results 10 ·
  Innovation & novelty 10 · Presentation & viva 15 · Objectives achieved 5 · Tangible outcome 10. Supervisor 50 =
  Individual contribution 20 · Documentation 15 · Regularity & progress 15.

### 1.10 Assessment, Phase II, Semester 8 (§10.2), 4 credits, 100 marks
| Component | Marks |
|---|---|
| Project report submission | 20 |
| Project submission presentation | 20 |
| Outcome produced | 60 |

Outcome scoring (`outcome_rule`):
| Outcome | Status | Marks |
|---|---|---|
| SCI / SCIE / Scopus-indexed journal | accepted or published | 60 |
| Scopus-indexed conference | published or presented | 50 |
| Scopus-indexed conference | accepted and registered | 40 |
| Patent | granted | 60 |
| Patent | published | 40 |
| Working product | deployed/working | 0–60, assessor's judgement (quality, completeness, deployment level) |
| Start-up / venture | — | 0–60, assessor's judgement (stage, validation, deployment, market, impact) |

- More than one outcome: **highest single one counts, capped at 60** **[C9]**. Patent only filed: 0 **[C9]**.
- Evidence required per outcome (acceptance letter, DOI, patent number, deployment URL, registration certificate).
- Internal and external assessment: external examiner role with time-limited login **[C12]**.

### 1.11 KPIs (§12)
| KPI | Target | Computed as |
|---|---|---|
| Approved projects in bank | 100% | teams linked to an approved bank entry ÷ teams |
| Repeated projects | 0 | teams whose title matched an earlier one and was overridden |
| Interdisciplinary | ≥ 30% | confirmed interdisciplinary teams ÷ teams, per department |
| Progress sheets | 100% | teams with an entry in the last N weeks ÷ teams |
| Defined tangible outcome | 100% | approved proposals with an outcome ÷ teams |
| SDG mapped | 100% where applicable | proposals with SDG or "Not applicable" ÷ teams |
| Assessment compliance | 100% | marks complete per phase ÷ expected |
| Final documentation | 100% | required Sem 7/8 submissions present ÷ teams |
Also counted: industry-sponsored projects, industry mentors, publications, IPR, prototypes/products, technology transfer,
start-ups, feedback (students, faculty, industry).

## 2. Mini Project (General Guidelines, Session 2026-27 onwards)

### 2.1 Basics
- Semester 6, 3 credits, 150 marks; work starts at the end of Semester 5 with **no assessment in Semester 5**.
- Topic, tech stack and group finalised in the **first week of Semester 6**.
- Team size: max **3**, preferred **2**; 3 only "in special cases" → a team of 3 needs a reason and committee approval.
- No individual guide: each team is mapped to a **domain steering committee** set up by the department.
- Problem statements: from the committee's pool, or student-proposed with **Dean's approval**.
- Student topics reach the committee **before the Semester 5 end-semester exams** (deadline setting).
- Independent of the Major Project. No paper or patent expected or marked.
- Presentations and reports go to **Moodle**; portal stores the Moodle link (and optionally the file) **[C14]**.

### 2.2 Assessment
| CA1, by MSE-1 | Marks |
|---|---|
| Problem understanding, relevance & objectives | 15 |
| Technology stack & justification | 15 |
| System design & solution planning | 15 |
| Initial implementation of modules & technical progress | 15 |
| Teamwork & individual contribution, presentation, demonstration & viva | 15 |
| **Total** | **75** |

| CA2, near MSE-2 | Marks |
|---|---|
| Final implementation & functionality | 20 |
| Testing, integration & quality of output | 10 |
| Individual contribution & technical understanding | 10 |
| Teamwork & project execution | 5 |
| Final presentation, demonstration & viva | 5 |
| Project report & documentation | 25 |
| **Total** | **75** |

Bands (shown beside the mark box as guidance; marks outside the chosen band need no reason, bands are hints):
| Level | 15-mark items | 25-mark report |
|---|---|---|
| Excellent | 13–15 | 22–25 |
| Good | 10–12 | 19–21 |
| Average | 7–9 | 15–18 |
| Poor | 0–6 | 0–14 |
Missing bands (System design 15; CA2 20/10/5 items): proportional default (Excellent ≥ 85%, Good ≥ 65%, Average ≥ 45%,
Poor below) **[C10]**.

### 2.3 Rules
- Evaluation on a **live demonstration**; source code and report mandatory; each student explains their contribution.
- **Marks per student.** Judges can "apply to all members" and then adjust one student.
- Assessors: panel members or steering committee nominated by the Dean.

## 3. Client rules (requirement list)
| Rule | Setting / behaviour |
|---|---|
| KIET Google only | `hd` must equal `kiet.edu`; externals only through invite logins **[C12]** |
| Students cannot change teams | No student endpoint mutates team membership or title; only change requests. A student's team request ([07 §3](07-registration-and-messages.md)) creates nothing until staff approve it |
| Member/title change deducts marks | `penalty_rule` switches; see 1.6 |
| Scores visible to students | Only after the phase is **published**; per component with remark, assessor role, time **[C5: per judge or averaged]** |
| Reject remarks to all members | Rejection always has a remark; notified to every member; permanent on the team timeline |
| Geocam during presentation | **Removed 9 Dec 2026** at the department's request: no presentation photo is taken. The `geo_snapshot` table stays (additive-only migrations); nothing writes to it |

## 4. How marks are calculated (`app/policy/marks.py`)

```
criterion_score(student, criterion) =
    single assessor        → that mark
    several panel judges   → average of their marks (setting: average | sum-then-scale | median), 2 decimals
component_score = Σ criterion_score over the component's criteria
phase_score     = Σ component_score
phase I total   = max(0, Σ phase_score (Sem 5, 6, 7) − penalties)
                  each penalty = percent × Σ phase_score, rounded to 2 decimals (base per C21)
phase II total  = report + presentation + outcome (outcome capped at 60)
```
- A phase result is **complete** for a student when every criterion has the required number of marks.
- Incomplete results show "awaiting marks", never a partial total presented as final.
- Every number shown to a student is reproducible from stored marks; a "how this was calculated" view lists each part.
