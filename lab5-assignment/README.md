# Lab Assignment 5: A Safe Client for the Exams Office

**Student:** Mai Abu Amsha - 120220681

## 1. Commands to Run Everything

To run the Room Booking Service:

```powershell
uvicorn room_service:app --port 8001 --no-access-log
```

To run the Exam Scheduler Service:

```powershell
uvicorn scheduler_service:app --port 8002 --no-access-log
```

Client commands:

```powershell
python exams.py rooms
python exams.py schedule EXAM0001 BSWE1111 2026-12-01 10 12 15
python exams.py schedule-batch exams.csv
```

## 2. Idempotency Test (Batch Run)

I created a CSV file with 3 exams and ran the batch scheduler twice.
First run (new exams):

```text
Results: {'ok': 3, 'replayed': 0, 'rejected': 0, 'unknown': 0}
```

Second run (same file, simulating a retry):

```text
Results: {'ok': 0, 'replayed': 3, 'rejected': 0, 'unknown': 0}
```

Explanation: The client derives the Idempotency-Key from the exam_id (using hashlib.sha256). When the batch is run again, the client sends the exact same keys. The Scheduler recognizes the keys, finds the saved replies, and returns them immediately without booking the exams again. This proves the batch is safe to run multiple times (Exactly-once semantics for the effect).

## 3. Why is a POST without a key never retried?

In exams.py, the call function checks: safe = method == "GET" or key is not None.
If a POST request is sent without an Idempotency-Key, the client sets attempts = 1.
This is because a POST without a key is not idempotent. If the first request succeeds but the network drops the reply, retrying it would create a duplicate booking (double booking). Therefore, the client refuses to retry it, and prints UNKNOWN to tell the user they must check manually before trying again.

## 4. The trail of one exam whose first reply was lost

To simulate a lost reply, we can set LOSE_FIRST_REPLY=1 on the Enrollment Service (or in our case, the Scheduler).
If the Scheduler does the work but delays the reply for 3 seconds, the client times out.

### What happens:

1. The client sends POST /exams with key abc123.

2. The Scheduler books the room and saves the reply under abc123, but delays the HTTP response.

3. The client times out and prints UNKNOWN.

4. The client retries automatically (because it has a key). It sends the same request with key abc123.

5. The Scheduler sees key abc123, skips the booking logic, and returns the saved response instantly.

6. The client receives the reply and prints OK 201 (answer replayed).

## 5. Answers to the "Read the Code" Questions (from uni.py)

### Why does the service compare a fingerprint of the body?

To prevent a client from reusing the same key for a different request by mistake. If the body changes but the key is the same, it returns 422.

### What would go wrong if a 503 were saved?

A 503 means "Service Unavailable" (a temporary error). If we saved it, the client would keep getting 503 even after the service is back up. We only save successful replies.

### Why is it a lost reply and not a lost request?

Because the middleware delays the response after call_next(request) has completed. This means the server did the work (saved the enrollment), but the client didn't get the confirmation.

### Which operations does call retry?

It retries GET, PUT, and DELETE (because they are idempotent). It also retries POST only if an Idempotency-Key is provided.

### Why keep the same X-Request-ID and Idempotency-Key?

The Request ID keeps the trace across services. The Idempotency-Key ensures the server doesn't repeat the work.

### Why "UNKNOWN" and not "failed"?

Because a timeout does not mean the request failed on the server. The server might have succeeded, and only the reply was lost. "UNKNOWN" tells the user to check the state before acting again.
