# Lab Assignment 7: Packaging Services with Docker Compose

**Student:** Mai Abu Amsha - `120220681`

---

## Commands to Run Everything

```powershell
# Start the whole system (build if needed)
docker compose up --build -d

# Check status
docker compose ps

# Create a course and enroll a student
python uni.py add-course BSWE4321 "Distributed Software Systems" 2 40
python uni.py enroll 120201234 BSWE4321

# Watch the notifier
docker compose logs notifier
docker compose exec notifier cat outbox.log

# Stop the system
docker compose down
```

---

## Experiment 1: The Whole System with One Command

- **Startup & Order:** All services started with one command (`docker compose up --build -d`).
  1. `rabbitmq` (healthy)
  2. `courses` (healthy)
  3. `enrollment` (waits for both `rabbitmq` and `courses`)
  4. `notifier` (waits for `rabbitmq`)
- **Build Time:** First build took **~99.7 seconds**.
- **Image Size:** _(Run `docker images` and note the size)_

**The notifier line for our enrollment:**

```text
notifier-1 | 10:13:38 [worker-1] sent 20979fcc to 120201234 (BSWE4321)
```

> **Note:** The worker name is `worker-1` (from `os.getenv("WORKER", ...)`), not the container hostname (because `notifier.py` in Lab 6 still used `worker-{pid}`).

---

## Experiment 2: Names and Networks

**Output of `resolve.py` from inside the `enrollment` container:**

```text
courses -> 172.20.0.2
rabbitmq -> 172.20.0.3
notifier -> 172.20.0.4
localhost -> 127.0.0.1
```

**Docker network inspect (`lab7-assignment_default`):**

| Service      | Container Name                 | IPv4 Address    |
| :----------- | :----------------------------- | :-------------- |
| `courses`    | `lab7-assignment-courses-1`    | `172.20.0.2/16` |
| `rabbitmq`   | `lab7-assignment-rabbitmq-1`   | `172.20.0.3/16` |
| `notifier`   | `lab7-assignment-notifier-1`   | `172.20.0.4/16` |
| `enrollment` | `lab7-assignment-enrollment-1` | `172.20.0.5/16` |

- **`localhost` inside `enrollment`:** Resolves to `127.0.0.1` (the container itself, not the host).
- **Who answers name lookups?** Docker's internal DNS (embedded in the Compose network).
- **Access from laptop:**
  - `http://courses:8001/courses` **does not work** (`courses` is not in host DNS).
  - `http://localhost:8001/courses` **works** because the port is published.

---

## Experiment 3: Startup Order and Failures

### 3.1 Without Health-Based Order

We replaced the notifier's `depends_on` with the short form (`depends_on: [rabbitmq]`), then ran `docker compose up -d`.

- **Observation:** The notifier started before RabbitMQ was ready and crashed with `AMQPConnectionError`. Docker restarted it multiple times (`RestartCount = 7`). After RabbitMQ became healthy, the notifier connected and worked.
- **Why relying on restarts is a poor design:** It causes repeated crashes, consumes resources, and does not guarantee correct order. It is better to use `condition: service_healthy`.

### 3.2 A Service Stops

We stopped `courses` (`docker compose stop courses`).

- `enrollment` became **unhealthy** (because `/health/ready` failed to reach `courses`).
- `POST /enrollments` during this time would return **`503 Service Unavailable`**.
- After `docker compose start courses`, `enrollment` returned to **healthy** automatically.

---

## Experiment 4: Several Copies of a Service

### 4.1 Three Workers

We scaled the notifier to 3 copies (`docker compose up -d --scale notifier=3`), created a course with capacity 90, and enrolled 9 students.

| Worker       | Emails Sent | Students                              |
| :----------- | :---------: | :------------------------------------ |
| `notifier-1` |      3      | `120200001`, `120200004`, `120200007` |
| `notifier-2` |      3      | `120200002`, `120200005`, `120200008` |
| `notifier-3` |      3      | `120200003`, `120200006`, `120200009` |

- **Load Distribution:** The 9 emails were shared equally among the 3 workers (3 each). No worker got nothing; each worker received messages because `prefetch_count=1` and the queue distributes messages among competing consumers.
- **Fault Tolerance:** If a worker is slow or crashes, the other workers pick up its messages.

### 4.2 Three Copies of Courses

We removed the `ports` lines from `courses` in `compose.yaml` (because 3 containers cannot all publish host port `8001`), then ran:

```powershell
docker compose up -d --scale courses=3
docker compose exec enrollment python resolve.py courses
docker compose exec enrollment python seed_courses.py
```

**Output of `resolve.py`:**

```text
courses -> 172.20.0.4, 172.20.0.6, 172.20.0.7
```

**Output of `seed_courses.py`:**

```text
PUT BSWE4321: 200
PUT BSWE4123: 200
PUT BSWE3311: 200
PUT BSWE3420: 200
PUT BSWE2210: 200

Asking for each course 3 times:
GET BSWE4321: [200, 200, 404]
GET BSWE4123: [404, 404, 404]
GET BSWE3311: [404, 404, 404]
GET BSWE3420: [404, 404, 404]
GET BSWE2210: [404, 404, 404]
```

**Who answered:**

```text
{'status': 'ready', 'container': 'b11f462b6cf5', 'courses': 2}
{'status': 'ready', 'container': 'b11f462b6cf5', 'courses': 2}
{'status': 'ready', 'container': 'b11f462b6cf5', 'courses': 2}
{'status': 'ready', 'container': '3d29a15f5607', 'courses': 0}
{'status': 'ready', 'container': 'b11f462b6cf5', 'courses': 2}
{'status': 'ready', 'container': '3d29a15f5607', 'courses': 0}
```

- **How many addresses does `courses` resolve to now?**
  3 addresses (`172.20.0.4`, `172.20.0.6`, `172.20.0.7`).
- **Why every `PUT` answered `200`, yet many `GET`s answered `404`:**
  `courses` has 3 replicas, each with its own in-memory `courses` dictionary. `PUT` goes to one replica (random load balancing), which stores the course in its memory. `GET` may go to a different replica, which does not have the course $\rightarrow$ `404`. The "Who answered" lines show different containers (`b11f462b6cf5` has 2 courses, `3d29a15f5607` has 0 courses).
- **What must change before `courses` can run as several copies?**
  The service must be **stateless** (no in-memory data). Data must be stored in a shared database (e.g., PostgreSQL, Redis) that all replicas read from and write to. This is what Lab 9 will introduce (data tier).

---

## Read the Code Answers

| Question                                                                                                                          | Answer                                                                                                                                                                                                                                                   |
| :-------------------------------------------------------------------------------------------------------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Why is `COURSES_URL` set to `http://courses:8001` and not `http://localhost:8001`?**                                            | Inside the `enrollment` container, `localhost` refers to the container itself, not the `courses` container. `courses` is the service name resolved by Docker DNS.                                                                                        |
| **What does `condition: service_healthy` make Compose wait for? How does Docker decide that `rabbitmq` is healthy?**              | It waits until the `rabbitmq` container's healthcheck passes. Docker runs `rabbitmq-diagnostics -q ping` every 5s.                                                                                                                                       |
| **The ready check of the Enrollment Service calls the Courses Service, but its live check does not. Why must they be different?** | `/health/live` only checks that the process is running (fast, no dependencies). `/health/ready` checks that the service can actually serve requests (depends on Courses Service). If the ready check fails, the service is not ready to receive traffic. |
| **Only `enrollment` and `courses` publish a port, and `notifier` none. Why does the `notifier` not need one?**                    | The `notifier` is a worker that consumes messages from RabbitMQ; it does not receive HTTP requests from outside. Therefore, it does not need a published port.                                                                                           |

---

## Summary of Results

| Experiment | Goal                          | Result                                                            |
| :--------: | :---------------------------- | :---------------------------------------------------------------- |
|   **1**    | Whole system with one command | All services started, healthy, `enrollment` reached `notifier`    |
|   **2**    | Names and networks            | `courses` resolves to internal IP; `localhost` = container itself |
|  **3.1**   | Startup order without health  | Notifier crashed 7 times, then connected                          |
|  **3.2**   | A service stops               | `enrollment` became unhealthy; after restart, healthy again       |
|  **4.1**   | Three workers                 | 9 emails shared equally (3 each)                                  |
|  **4.2**   | Three copies of Courses       | `PUT 200`, `GET 404` (each replica has its own memory)            |
