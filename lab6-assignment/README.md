# Lab Assignment 6: Asynchronous Task Queues and Messaging

**Student:** Mai Abu Amsha - 120220681

## Commands to Run Everything

```powershell
# 1. Start RabbitMQ
docker start rabbitmq

# 2. Start services (in separate terminals)
uvicorn courses_service:app --port 8001 --no-access-log
uvicorn enrollment_service:app --port 8002 --no-access-log

# 3. Start worker
$env:WORKER="A"; $env:NOTIFY_DELAY="0.5"; python notifier.py

# 4. Publish test events
python send_events.py 20
```

## Experiment 1: Two workers share one queue

| Worker    | Emails sent |
| :-------- | :---------- |
| A         | 10          |
| B         | 10          |
| **Total** | **20**      |

- No event was sent twice, and no event was lost.
- In the management page (`notifications` queue), `Ready` decreased as workers took messages, and `Unacked` stayed at 1 per worker (because `prefetch_count=1`).
- When worker B was stopped, worker A processed all remaining messages. To speed up delivery, we can add more workers or reduce `NOTIFY_DELAY`.

## Experiment 2: A worker stops in the middle

Worker A was stopped with `Ctrl+C` after it had taken a message but before it acked it. Worker B took over.

| Worker    | Emails sent |
| :-------- | :---------- |
| A         | 1           |
| B         | 9           |
| **Total** | **10**      |

- No event was lost. The message that A was processing returned to the queue (`Ready`) because A did not send `ack` before stopping.
- **Broker action:** it re-queued the unacked message.
- **Critical line in `notifier.py`:** `ch.basic_ack(method.delivery_tag)` is placed **after** `send_email(event)`. If ack were before, the message would be lost.

## Experiment 3: The Enrollment Service publishes events

### 3.1 Normal operation

After enrolling two students, the worker sent two emails:

| Event    | Worker | Result                       |
| :------- | :----- | :--------------------------- |
| 299caee7 | A      | sent to 120201234 (BSWE4321) |
| ff3da87d | A      | sent to 120201235 (BSWE4321) |

`outbox.log` had 2 lines.

### 3.2 Worker stopped

| Step                                   | Value |
| :------------------------------------- | :---- |
| Students enrolled while worker stopped | 5     |
| `Ready` in notifications queue         | 5     |
| `outbox.log` after worker restart      | 7     |

- Worker A was stopped (`Ctrl+C`).
- 5 students were enrolled (`120201236`..`120201240`).
- In RabbitMQ management, `notifications` queue showed `Ready = 5`.
- After restarting worker A, it processed all 5 messages.
- `outbox.log` count became 7 (2 + 5).

### 3.3 Broker stopped

| Step                           | Result                  |
| :----------------------------- | :---------------------- |
| Student enrolled (`120201241`) | `201 Created`           |
| Event published to RabbitMQ    | No (broker down)        |
| Email sent                     | No (event never queued) |

- RabbitMQ was stopped (`docker stop rabbitmq`).
- One student was enrolled (`120201241`).
- The student received `201 Created` (enrollment saved), but the event was **not published** because RabbitMQ was down.
- Since our simplified Enrollment Service does not write a log file, `enrollment.log` is not present. In a full implementation (with `observability.py`), it would record `event NOT published`.
- This email will never be sent. To fix it, we need **Outbox Pattern**: save the event in the same database transaction as the enrollment, then a background worker publishes it later.

## Experiment 4: Temporary failures and poison messages

Worker was restarted with `NOTIFY_FAIL_RATE=0.4` and `NOTIFY_DELAY=0.1`. Ten events plus one poison message were published.

| Message type                         | Result                                            |
| :----------------------------------- | :------------------------------------------------ |
| Valid JSON (some)                    | Sent (some after retry)                           |
| Valid JSON (failed 3 times)          | Moved to `notifications.dead`                     |
| Poison message (`{this is not JSON`) | Moved to `notifications.dead` (reason=`rejected`) |

Example of retry lines:

```text
09:45:49 [A] 96bddbb2 attempt 1 failed (mail server not answering); retry in 0.5 s
09:45:51 [A] sent 96bddbb2 to 120200004 (BSWE4123)
```

`peek_dead.py` showed:

| #   | reason   | attempts | body                |
| :-- | :------- | :------- | :------------------ |
| 1   | rejected | 1        | `{this is not JSON` |
| 2   | rejected | 1        | `{this is not JSON` |

- With `MAX_ATTEMPTS=1`, every failing message goes to DLQ immediately without retry.
- For a real mail server, `MAX_ATTEMPTS=3` is a good balance: it allows temporary failures to recover while not delaying detection of permanent failures too much.

## Read the Code Answers

| Question                                                      | Answer                                                                                          |
| :------------------------------------------------------------ | :---------------------------------------------------------------------------------------------- |
| Where is the message acked?                                   | After `send_email(event)` succeeds. If ack were at the start, a crash would lose the message.   |
| What does `prefetch_count=1` do?                              | Each worker takes at most one unacked message at a time.                                        |
| Why reject non-JSON immediately but retry mail-server errors? | A malformed message will never succeed; retrying wastes time. A mail-server error is temporary. |
| Why publish retries directly to the queue (`exchange=""`)?    | To avoid re-routing to other queues. The message should go back only to `notifications`.        |

## Summary of Results

| Experiment | Goal                           | Result                                      |
| :--------- | :----------------------------- | :------------------------------------------ |
| 1          | Two workers share 20 events    | A=10, B=10, no loss                         |
| 2          | Worker stops mid-processing    | A=1, B=9, no loss (re-queued)               |
| 3.1        | Enrollment publishes events    | Worker received 2 events                    |
| 3.2        | Worker stopped, then restarted | 5 events queued, then processed             |
| 3.3        | RabbitMQ stopped               | Enrollment succeeds, event lost (no Outbox) |
| 4          | Temporary failures + poison    | Retries + DLQ works                         |

## Challenge: Duplicates and a second subscriber

### 1. Idempotent worker

- We modified `notifier.py` to save each `message_id` in `sent_ids.txt` after sending an email.
- Before sending, the worker checks `sent_ids.txt`; if the ID is already there, it skips the message and acks it.
- Test: worker was started with `CRASH_AFTER_SEND=3`, crashed after 3 emails. On restart, it did not re-send those emails (they were in `sent_ids.txt`), and only processed remaining messages.
- Result: `outbox.log` and `sent_ids.txt` both had 6 entries (no duplicates).

### 2. Publish-subscribe: stats.py

- We created `stats.py`, a second consumer with its own queue `stats`, bound to `enrollment.*`.
- It counts enrollments per course and prints after each event.
- Test: 20 events published, `stats.py` received all 20 (counts: BSWE4321=7, BSWE3311=7, BSWE4123=6).
- `notifier.py` (worker A) also received all 20 (because its queue is separate).
- Explanation: each queue bound to `enrollment.*` receives a copy of every event. Notifiers share messages only if they use the same queue.

### 3. Bonus: dlq_requeue.py

- We created `dlq_requeue.py` to move valid JSON messages from `notifications.dead` back to `notifications`, leaving poison messages in DLQ.
- Result: moved 0 valid messages, left 1 poison message (because the valid message was already processed or not JSON).
