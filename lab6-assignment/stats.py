"""Lab 6 - stats consumer: counts enrollments per course."""
import json
from collections import Counter
from messaging import connect, declare

QUEUE, BINDING = "stats", "enrollment.*"
counts = Counter()

def handle(ch, method, props, body):
    try:
        event = json.loads(body)
        code = event["course_code"]
    except (ValueError, KeyError, TypeError):
        ch.basic_nack(method.delivery_tag, requeue=False)
        return
    counts[code] += 1
    print(f"stats: {code} -> {counts[code]} total", flush=True)
    ch.basic_ack(method.delivery_tag)

if __name__ == "__main__":
    conn = connect()
    ch = conn.channel()
    declare(ch, QUEUE, BINDING)
    ch.basic_qos(prefetch_count=1)
    ch.basic_consume(QUEUE, handle)
    print("stats worker waiting...", flush=True)
    ch.start_consuming()