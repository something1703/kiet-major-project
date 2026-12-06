// (c) 500 uploads of 10 MB spread over an hour, one student per team.
import http from "k6/http";
import { check } from "k6";
import { BASE, DATA, headers } from "./common.js";

const MB = Number(__ENV.MB || 10);
// A PDF header so the byte-signature check accepts it, padded to size.
const PDF = "%PDF-1.4\n% load test\n" + "0".repeat(MB * 1024 * 1024 - 22);
const UPLOADERS = DATA.uploads.students;

export const options = {
  scenarios: {
    uploads: {
      executor: "constant-arrival-rate",
      rate: Math.min(500, UPLOADERS.length),
      timeUnit: "1h",
      duration: __ENV.DURATION || "1h",
      preAllocatedVUs: 20,
      maxVUs: 60,
    },
  },
  // A 10 MB upload is bounded by the campus link, not the server: the time target is for the response after it arrives.
  thresholds: { http_req_failed: ["rate<0.001"], checks: ["rate>0.999"], http_req_waiting: ["p(95)<2000"] },
};

export default function () {
  const student = UPLOADERS[__ITER % UPLOADERS.length];
  const form = { team_id: student.team_id, file: http.file(PDF, "load-report.pdf", "application/pdf") };
  const sent = http.post(`${BASE}/api/slots/${DATA.uploads.slot_id}/submissions`, form, { ...headers(student.token), tags: { name: "upload" } });
  check(sent, { "upload 201": (r) => r.status === 201 });
}
