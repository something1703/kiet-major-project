// (d) Admin lists over 10,000 people: paging, filtering and searching, as the People screen does.
import { check, sleep } from "k6";
import { DATA, THRESHOLDS, get, pick } from "./common.js";

const { token, department_id: department } = DATA.people;
const SEARCHES = ["load", "student 01", "faculty 00", "000", "l"];

export const options = {
  scenarios: { admins: { executor: "constant-vus", vus: Number(__ENV.VUS || 20), duration: __ENV.DURATION || "10m" } },
  thresholds: THRESHOLDS,
};

export default function () {
  const offset = Math.floor(Math.random() * 190) * 50;
  check(get(`/api/people?department=${department}&limit=50&offset=${offset}`, token, { name: "people page" }), {
    "page 200": (r) => r.status === 200,
  });
  check(get(`/api/people?department=${department}&kind=student&limit=50`, token, { name: "people filter" }), {
    "filter 200": (r) => r.status === 200,
  });
  check(get(`/api/people?q=${encodeURIComponent(pick(SEARCHES))}&limit=50`, token, { name: "people search" }), {
    "search 200": (r) => r.status === 200,
  });
  sleep(1 + Math.random() * 2);
}
