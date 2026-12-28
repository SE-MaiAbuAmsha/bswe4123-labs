import os
import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from messaging import publish

app = FastAPI()
COURSES_URL = os.getenv("COURSES_URL", "http://localhost:8001")
TIMEOUT = float(os.getenv("TIMEOUT", "2.0"))
courses_api = httpx.Client(base_url=COURSES_URL, timeout=TIMEOUT)
enrollments = {}

class EnrollmentRequest(BaseModel):
    student_id: str
    course_code: str

@app.get("/health/live")
def live():
    return {"status": "ok"}

@app.get("/health/ready")
def ready():
    try:
        courses_api.get("/health/live", timeout=1.0).raise_for_status()
    except httpx.HTTPError:
        raise HTTPException(503, "The Courses Service is not reachable")
    return {"status": "ready"}

@app.post("/enrollments", status_code=201)
def enroll(req: EnrollmentRequest):
    r = httpx.get(f"{COURSES_URL}/courses/{req.course_code}")
    if r.status_code == 404:
        raise HTTPException(404, "Course not found")
    enrollments.setdefault(req.student_id, set()).add(req.course_code)
    try:
        publish("enrollment.created", {
            "student_id": req.student_id,
            "course_code": req.course_code
        })
    except Exception as e:
        print("publish failed:", e)
    return {"student_id": req.student_id, "course": req.course_code}