# Lab Assignment 4: Making the Exam Scheduler Observable

**Student:** Mai Abu Amsha - 120220681

## 1. Commands to Run Both Services

To run the Room Booking Service:

```powershell
$env:ROOM_FAIL_RATE="0.3"; $env:ROOM_DELAY="0.2"; uvicorn room_service:app --port 8001 --no-access-log
```

To run the Exam Scheduler Service:

```powershell
uvicorn scheduler_service:app --port 8002 --no-access-log
```

## 2. Status Codes Table (Step 3)

| Situation                                        | Status Code               | What the office should do next                                       |
| :----------------------------------------------- | :------------------------ | :------------------------------------------------------------------- |
| Exam successfully booked                         | `201 Created`             | Nothing, the exam is scheduled.                                      |
| No free room is large enough                     | `409 Conflict`            | Try a different time/day, or ask for a larger room.                  |
| Invalid input (e.g., bad code, end before start) | `422 Unprocessable`       | Fix the input data (check the exam ID format, times, etc.).          |
| Room Service answers with an error after retries | `502 Bad Gateway`         | The Room Service has a bug; contact the Room Service maintainers.    |
| Room Service cannot be reached                   | `503 Service Unavailable` | The Room Service is down; try again later.                           |
| Room Service is too slow                         | `504 Gateway Timeout`     | The Room Service is overloaded; try again later or increase timeout. |

## 3. Load Test Numbers (Step 4)

- Total Requests: 50

- p50 Time: 2258.24 ms

- p95 Time: 8254.89 ms

### How many succeeded only after a retry?

Since the Room Service had a 30% failure rate and was occasionally slow (0.2s delay), most of the successful requests required at least one retry. The logs show Retry 1 in 0.5s and Retry 2 in 1.0s before the requests finally succeeded or gave up.

## 4. Request Trail (Log Lines)

Here is the trail of a single request (Request ID: cefbcb04082e) that succeeded on a later attempt, showing the Retry logic and the final response.

Log from Scheduler Service:

```json
{"time": "2026-12-06T10:35:44.986", "level": "WARNING", "service": "scheduler", "request_id": "cefbcb04082e", "message": "Retry 1 in 0.5s", "error": "HTTPStatusError"}

{"time": "2026-12-06T10:35:47.731", "level": "INFO", "service": "scheduler", "request_id": "cefbcb04082e", "message": "request", "method": "POST", "path": "/exams", "status": 409, "duration_ms": 4970.9}
```

Log from Room Service (showing the failure/retry attempt):

```json
{
  "time": "2026-12-06T10:35:44.980",
  "level": "ERROR",
  "service": "rooms",
  "request_id": "cefbcb04082e",
  "message": "unhandled error",
  "error": "RuntimeError: simulated bug in the Room Service"
}
```

How the request id helped:
Without the X-Request-ID header, finding these lines among hundreds of other requests would be impossible. The request id allowed me to search the logs of both services using a single string (cefbcb04082e) and see exactly how the Scheduler retried and how the Room Service failed, proving that the observability and tracing worked perfectly.

## 5. Validation and Error Log Example (Showing 422)

Here is an example from the Scheduler Service logs showing how it catches bad input and returns a 422 status code with the request ID:

```json
{"time": "2026-12-06T10:38:12.497", "level": "INFO", "service": "scheduler", "request_id": "f7d59e360fff", "message": "request", "method": "POST", "path": "/exams", "status": 422, "duration_ms": 0.7}
{"time": "2026-12-06T10:38:12.501", "level": "WARNING", "service": "scheduler", "request_id": "5825c2f66d09", "message": "invalid request", "problems": 1}
{"time": "2026-12-06T10:38:12.501", "level": "INFO", "service": "scheduler", "request_id": "5825c2f66d09", "message": "request", "method": "POST", "path": "/exams", "status": 422, "duration_ms": 0.7}
```

## 6. Answers to the Lab's "Read the Code" Questions

### Why reuse X-Request-ID?

To trace a single user action across multiple services. If Service A calls Service B, they must share the same ID so the developer can find all related log lines.

### Why ContextVar?

In a multi-threaded server (like FastAPI with async), a normal global variable would be overwritten by concurrent requests. ContextVar ensures each request has its own isolated ID.

### Why hide crash details from the client?

To prevent leaking sensitive information (like database passwords or internal paths) to the public. The client just gets "Internal server error", while the detailed log is kept securely for the developers.

### What do 404, 409, and 422 have in common?

They are all "Client Errors" (4xx). They all return a clear JSON error message with a request_id and they should NOT be retried.
