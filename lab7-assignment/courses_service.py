from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import socket

app = FastAPI()
courses = {}

class Course(BaseModel):
    code: str
    title: str
    credits: int
    capacity: int

@app.post("/courses", status_code=201)
def create_course(course: Course):
    if course.code in courses:
        raise HTTPException(409, "exists")
    courses[course.code] = course
    return course

# ====== الجزء الجديد (PUT) ======
@app.put("/courses/{code}")
def replace_course(code: str, course: Course):
    courses[code] = course
    return course
# ================================

@app.get("/health/live")
def live():
    return {"status": "ok"}

@app.get("/health/ready")
def ready():
    return {"status": "ready", "container": socket.gethostname(), "courses": len(courses)}

@app.get("/courses/{code}")
def get_course(code: str):
    if code not in courses:
        raise HTTPException(404, "not found")
    return courses[code]