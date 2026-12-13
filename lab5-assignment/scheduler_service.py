import os
import time
import httpx
from datetime import datetime
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field, field_validator
from observability import setup, request_id
import hashlib
from fastapi import Header, Response

app = FastAPI(title="Exam Scheduler Service")
log = setup(app, "scheduler")

ROOM_SERVICE_URL = os.getenv("ROOM_SERVICE_URL", "http://localhost:8001")
TIMEOUT = float(os.getenv("SCHEDULER_TIMEOUT", "2.0"))
MAX_RETRIES = int(os.getenv("SCHEDULER_RETRIES", "3"))

class ExamRequest(BaseModel):
    exam_id: str = Field(pattern=r"^[A-Z]{4}\d{4}$", examples=["EXAM4321"])
    course_code: str = Field(pattern=r"^[A-Z]{4}\d{4}$", examples=["BSWE4321"])
    day: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    start_hour: int = Field(ge=8, le=19)
    end_hour: int = Field(ge=9, le=20)
    students: int = Field(ge=1, le=500)


def fetch_with_retry(method: str, url: str, **kwargs):
    delay = 0.5
    headers = {"X-Request-ID": request_id()} 
    
    for attempt in range(MAX_RETRIES + 1):
        try:
            response = httpx.request(method, url, timeout=TIMEOUT, headers=headers, **kwargs)
            if response.status_code in [404, 409, 422]:
                return response
            response.raise_for_status()
            return response
        except (httpx.TimeoutException, httpx.ConnectError, httpx.HTTPStatusError) as e:
            if attempt == MAX_RETRIES:
                if isinstance(e, httpx.TimeoutException):
                    raise HTTPException(504, "Room Service is too slow")
                elif isinstance(e, httpx.ConnectError):
                    raise HTTPException(503, "Room Service is unreachable")
                else:
                    raise HTTPException(502, "Room Service gave a bad answer after retries")
            log.warning(f"Retry {attempt+1} in {delay}s", extra={"fields": {"error": type(e).__name__}})
            time.sleep(delay)
            delay *= 2


saved_replies: dict[str, dict] = {}

@app.post("/exams", status_code=201)
def schedule_exam(req: ExamRequest, response: Response, idempotency_key: str | None = Header(default=None, min_length=8)):
    fingerprint = hashlib.sha256(req.model_dump_json().encode()).hexdigest()
    if idempotency_key and idempotency_key in saved_replies:
        log.info("idempotent replay", extra={"fields": {"key": idempotency_key}})
        saved = saved_replies[idempotency_key]
        if saved["fingerprint"] != fingerprint:
            raise HTTPException(422, "This Idempotency-Key was already used for a different request")
        response.headers["Idempotent-Replayed"] = "true"
        return saved["body"]

    rooms_resp = fetch_with_retry("GET", f"{ROOM_SERVICE_URL}/rooms")
    rooms = rooms_resp.json()

    available_rooms = [r for r in rooms if r["capacity"] >= req.students]
    available_rooms.sort(key=lambda r: r["capacity"])

    for room in available_rooms:
        booking_id = f"exam-{req.exam_id}"
        payload = {
            "room_id": room["id"], "date": req.day,
            "start_hour": req.start_hour, "end_hour": req.end_hour,
            "purpose": f"Exam {req.course_code}"
        }
        resp = fetch_with_retry("PUT", f"{ROOM_SERVICE_URL}/bookings/{booking_id}", json=payload)
        
        if resp.status_code in [200, 201]:
            body = {"message": "Exam booked", "room": room["id"], "booking_id": booking_id}
            
            if idempotency_key:
                saved_replies[idempotency_key] = {"fingerprint": fingerprint, "body": body}
                
            log.info("exam booked", extra={"fields": {"exam_id": req.exam_id, "room": room["id"]}})
            return body
            
    raise HTTPException(409, "No free room is large enough for this exam")