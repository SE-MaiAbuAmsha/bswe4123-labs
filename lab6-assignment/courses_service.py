from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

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

@app.get("/courses/{code}")
def get_course(code: str):
    if code not in courses:
        raise HTTPException(404, "not found")
    return courses[code]