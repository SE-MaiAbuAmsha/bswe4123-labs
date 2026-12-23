"""Lab 6 - move valid JSON messages from notifications.dead back to notifications."""
import json
from messaging import connect, declare, EXCHANGE

QUEUE = "notifications"
DEAD = "notifications.dead"

with connect() as conn:
    ch = conn.channel()
    declare(ch, QUEUE, "enrollment.*")
    moved = 0
    poisoned = 0
    while True:
        method, props, body = ch.basic_get(DEAD, auto_ack=False)
        if method is None:
            break
        try:
            json.loads(body)
            ch.basic_publish(exchange=EXCHANGE, routing_key="enrollment.created",
                             body=body, properties=props)
            ch.basic_ack(method.delivery_tag)
            moved += 1
        except Exception:
            # Leave the poison message in the queue, but do not loop forever:
            ch.basic_nack(method.delivery_tag, requeue=True)
            poisoned += 1
            break   # stop after one poison message
    print(f"moved {moved} valid messages back to {QUEUE}, left {poisoned} poison message(s)")