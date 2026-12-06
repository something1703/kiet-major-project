// (b) 300 judges save a mark every 10 seconds for 30 minutes, on their own team's sheet.
import http from "k6/http";
import { check, sleep } from "k6";
import { BASE, DATA, THRESHOLDS, headers, pick } from "./common.js";

const JUDGES = DATA.marking.judges;

export const options = {
  scenarios: {
    judging: { executor: "constant-vus", vus: JUDGES.length, duration: __ENV.DURATION || "30m" },
  },
  thresholds: { ...THRESHOLDS, "http_req_duration{name:save mark}": ["p(95)<500"] },
};

export default function () {
  const judge = JUDGES[(__VU - 1) % JUDGES.length];
  const criterion = pick(judge.criteria);
  const body = JSON.stringify({
    phase_id: DATA.marking.phase_id,
    team_id: judge.team_id,
    criterion_id: criterion.id,
    student_id: pick(judge.students),
    // Any value within the criterion's maximum, in halves, like the scoring screen.
    value: (Math.floor(Math.random() * (criterion.max * 2 + 1)) / 2).toFixed(1),
  });
  const saved = http.put(`${BASE}/api/marks`, body, { ...headers(judge.token, { "Content-Type": "application/json" }), tags: { name: "save mark" } });
  check(saved, { "mark saved": (r) => r.status === 200 });
  sleep(10);
}
