// Shared by the k6 scenarios (Phase 5 step 4). BASE is the site (Caddy), so requests take the same path as real ones.
import http from "k6/http";

export const BASE = (__ENV.BASE || "https://projects-staging.kiet.edu").replace(/\/$/, "");
// Built by `python -m app.load_fixture` on staging; holds session tokens, never committed.
export const DATA = JSON.parse(open(__ENV.FIXTURE || "./fixture.json"));

// The deployment targets: p95 under 500 ms and no errors.
export const THRESHOLDS = {
  http_req_duration: ["p(95)<500"],
  http_req_failed: ["rate<0.001"],
  checks: ["rate>0.999"],
};

export function headers(token, extra = {}) {
  return { headers: { Authorization: `Bearer ${token}`, Accept: "application/json", ...extra } };
}

export function get(path, token, tags = {}) {
  return http.get(`${BASE}${path}`, { ...headers(token), tags });
}

export function pick(list) {
  return list[Math.floor(Math.random() * list.length)];
}
