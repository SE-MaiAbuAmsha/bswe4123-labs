"""Lab 7 - a minimal client for the Courses and Enrollment services."""
import sys
import httpx

COURSES_URL = "http://localhost:8001"
ENROLL_URL = "http://localhost:8002"

def show(label, response):
    print(f"{label:<45} -> {response.status_code} {response.text[:120]}")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python uni.py add-course CODE TITLE CREDITS CAPACITY | enroll STUDENT CODE")
        sys.exit(1)

    cmd = sys.argv[1]
    with httpx.Client(timeout=10.0) as client:
        if cmd == "add-course":
            code, title, credits, capacity = sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5])
            r = client.put(f"{COURSES_URL}/courses/{code}",
                           json={"code": code, "title": title, "credits": credits, "capacity": capacity})
            show(f"PUT /courses/{code}", r)
        elif cmd == "enroll":
            student, code = sys.argv[2], sys.argv[3]
            r = client.post(f"{ENROLL_URL}/enrollments",
                            json={"student_id": student, "course_code": code})
            show(f"POST /enrollments ({student} -> {code})", r)
        else:
            print(f"Unknown command: {cmd}")