// k6 load smoke script matching NFR-001 (p95 < 150ms board/tickets, p95 < 300ms FTS search)
import http from "k6/http";
import { check, sleep } from "k6";

export const options = {
  vus: 20,
  duration: "30s",
  thresholds: {
    "http_req_duration{endpoint:board}": ["p(95)<150"],
    "http_req_duration{endpoint:search}": ["p(95)<300"],
    http_req_failed: ["rate<0.01"],
  },
};

const BASE_URL = __ENV.AEGIS_BASE_URL || "http://127.0.0.1:18000";
const EMAIL = __ENV.INITIAL_ADMIN_EMAIL || "admin@office.local";
const PASSWORD = __ENV.INITIAL_ADMIN_PASSWORD || "AegisDevSeed#2026!";

export function setup() {
  const res = http.post(
    `${BASE_URL}/api/v1/auth/login`,
    JSON.stringify({ email: EMAIL, password: PASSWORD }),
    { headers: { "Content-Type": "application/json" } },
  );
  check(res, { "login ok": (r) => r.status === 200 });
  return { cookie: res.headers["Set-Cookie"] || "" };
}

export default function (data) {
  const headers = { Cookie: data.cookie };
  const r1 = http.get(`${BASE_URL}/api/v1/projects/CORE/tickets?limit=50`, {
    headers,
    tags: { endpoint: "board" },
  });
  check(r1, { "board 200": (r) => r.status === 200 });

  const r2 = http.get(`${BASE_URL}/api/v1/search?q=webhook`, {
    headers,
    tags: { endpoint: "search" },
  });
  check(r2, { "search 200": (r) => r.status === 200 });
  sleep(0.2);
}
