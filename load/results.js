// (a) 2,000 students open their results within 10 minutes of publishing. Most arrive in the first two minutes.
import { check, sleep } from "k6";
import { DATA, THRESHOLDS, get } from "./common.js";

export const options = {
  scenarios: {
    publish: {
      executor: "ramping-arrival-rate",
      startRate: 1,
      timeUnit: "1s",
      preAllocatedVUs: 200,
      maxVUs: 600,
      stages: [
        { duration: "1m", target: 25 }, // the notification lands
        { duration: "2m", target: 10 },
        { duration: "7m", target: 1 },
      ],
    },
  },
  thresholds: THRESHOLDS,
};

export default function () {
  const student = DATA.results[(__ITER + __VU) % DATA.results.length];
  // What the results page asks for: who am I, then my results.
  check(get("/api/me", student.token, { name: "me" }), { "me 200": (r) => r.status === 200 });
  const results = get("/api/me/results", student.token, { name: "my results" });
  check(results, {
    "results 200": (r) => r.status === 200,
    "a published phase": (r) => r.status === 200 && r.json("phases").length > 0,
  });
  sleep(Math.random() * 3);
}
