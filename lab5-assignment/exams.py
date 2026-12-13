import argparse
import hashlib
import json
import os
import sys
import time
import uuid
from datetime import datetime
import httpx

SCHED_URL = os.getenv("SCHED_URL", "http://localhost:8002")
ROOM_URL = os.getenv("ROOM_URL", "http://localhost:8001")
TIMEOUT = float(os.getenv("UNI_TIMEOUT", "10.0")) 
RETRIES = int(os.getenv("UNI_RETRIES", "3"))
LOG_FILE = os.getenv("UNI_LOG_FILE", "client.log")

def log(level, message, rid, **fields):
    entry = {"time": datetime.now().isoformat(timespec="milliseconds"), "level": level,
             "service": "client", "request_id": rid, "message": message, **fields}
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")

def call(method, url, body=None, key=None):
    rid = uuid.uuid4().hex[:12]
    headers = {"X-Request-ID": rid}
    if key: headers["Idempotency-Key"] = key
    
    safe = method == "GET" or key is not None
    attempts = RETRIES if safe else 1
    start = time.perf_counter()
    
    for attempt in range(1, attempts + 1):
        try:
            reply = httpx.request(method, url, json=body, headers=headers, timeout=TIMEOUT)
            if reply.status_code < 500:
                log("INFO", "request", rid, status=reply.status_code, attempts=attempt)
                return reply, rid
            reason = f"status {reply.status_code}"
        except httpx.TimeoutException:
            reason = "timeout"
        except httpx.ConnectError:
            reason = "cannot connect"
            
        log("WARNING", "attempt failed", rid, attempt=attempt, reason=reason)
        if attempt < attempts:
            time.sleep(0.5 * 2 ** (attempt - 1))
            
    log("ERROR", "operation failed", rid)
    return None, rid

def show(reply, rid, ok_text):
    if reply is None:
        print(f"? no answer: the outcome is UNKNOWN. Check before trying again. [request {rid}]")
        return False
    if reply.status_code < 300:
        again = " (answer replayed)" if reply.headers.get("Idempotent-Replayed") else ""
        print(f"OK {reply.status_code} {ok_text}{again} [request {rid}]")
        return True
    
    error = reply.json().get("error", {})
    print(f"X {reply.status_code} {error.get('message', reply.text)} [request {rid}]")
    for d in error.get("details", []):
        print(f"    {d['field']}: {d['problem']}")
    return False

def cmd_rooms(args):
    reply, rid = call("GET", f"{ROOM_URL}/rooms")
    if show(reply, rid, "rooms:"):
        for r in reply.json():
            print(f"    {r['id']} {r['building']} capacity {r['capacity']}")

def cmd_schedule(args):
    body = {"exam_id": args.exam_id, "course_code": args.course, "day": args.day,
            "start_hour": args.start, "end_hour": args.end, "students": args.students}
    key = uuid.uuid4().hex 
    reply, rid = call("POST", f"{SCHED_URL}/exams", body, key=key)
    show(reply, rid, f"exam {args.exam_id} scheduled")

def cmd_schedule_batch(args):
    with open(args.file, encoding="utf-8") as f:
        lines = [line.strip() for line in f if line.strip() and not line.startswith("#")]
    
    results = {"ok": 0, "replayed": 0, "rejected": 0, "unknown": 0}
    for line in lines:
        exam_id, course, day, start, end, students = [p.strip() for p in line.split(",")]
        body = {"exam_id": exam_id, "course_code": course, "day": day,
                "start_hour": int(start), "end_hour": int(end), "students": int(students)}
        
        key = hashlib.sha256(exam_id.encode()).hexdigest()[:32]
        
        reply, rid = call("POST", f"{SCHED_URL}/exams", body, key=key)
        if reply is None:
            results["unknown"] += 1
        elif reply.headers.get("Idempotent-Replayed"):
            results["replayed"] += 1
        elif reply.status_code < 300:
            results["ok"] += 1
        else:
            results["rejected"] += 1
    print(f"\nResults: {results}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(required=True)
    
    p = sub.add_parser("rooms"); p.set_defaults(func=cmd_rooms)
    
    p = sub.add_parser("schedule")
    p.add_argument("exam_id"); p.add_argument("course"); p.add_argument("day")
    p.add_argument("start", type=int); p.add_argument("end", type=int); p.add_argument("students", type=int)
    p.set_defaults(func=cmd_schedule)
    
    p = sub.add_parser("schedule-batch")
    p.add_argument("file")
    p.set_defaults(func=cmd_schedule_batch)
    
    args = parser.parse_args()
    args.func(args)