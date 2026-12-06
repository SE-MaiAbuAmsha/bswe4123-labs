import httpx
import time
import statistics

SCHED = "http://localhost:8002"
times = []
success = 0

print("Sending 50 requests...")
with httpx.Client(timeout=15.0) as client:
    for i in range(50):
        start = time.perf_counter()
        try:
            r = client.post(f"{SCHED}/exams", json={
                "exam_id": f"EXAM{i:04d}v2",
                "course_code": "BSWE1111", 
                "day": "2026-12-01", 
                "start_hour": 10, 
                "end_hour": 12, 
                "students": 10
            })
            if r.status_code in [200, 201]:
                success += 1
            times.append((time.perf_counter() - start) * 1000)
        except Exception as e:
            print(f"Request {i} failed completely: {e}")
            
print(f"\nFinished. Success: {success}/50")
if times:
    times.sort()
    p50 = statistics.median(times)
    p95 = times[int(len(times) * 0.95)]
    print(f"p50: {p50:.2f} ms")
    print(f"p95: {p95:.2f} ms")