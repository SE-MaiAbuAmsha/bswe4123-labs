import httpx
COURSES = "http://localhost:8001"
SCHED = "http://localhost:8002"

cases = [
    ("valid exam", "POST", f"{SCHED}/exams", {"exam_id": "EXAM1111", "course_code": "BSWE1111", "day": "2026-12-01", "start_hour": 10, "end_hour": 12, "students": 40}),
    ("bad code", "POST", f"{SCHED}/exams", {"exam_id": "bad", "course_code": "BSWE1111", "day": "2026-12-01", "start_hour": 10, "end_hour": 12, "students": 40}),
    ("end before start", "POST", f"{SCHED}/exams", {"exam_id": "EXAM1111", "course_code": "BSWE1111", "day": "2026-12-01", "start_hour": 12, "end_hour": 10, "students": 40}),
    ("too many students", "POST", f"{SCHED}/exams", {"exam_id": "EXAM1111", "course_code": "BSWE1111", "day": "2026-12-01", "start_hour": 10, "end_hour": 12, "students": 600}),
    ("past day", "POST", f"{SCHED}/exams", {"exam_id": "EXAM1111", "course_code": "BSWE1111", "day": "2020-01-01", "start_hour": 10, "end_hour": 12, "students": 40})
]
with httpx.Client(timeout=10.0) as client:
    for name, method, url, body in cases:
        r = client.request(method, url, json=body)
        print(f"[{name}] {r.status_code} - {r.text[:100]}")