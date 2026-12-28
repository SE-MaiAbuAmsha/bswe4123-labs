"""Lab 7 - show the addresses that each name resolves to, from inside a container."""
import socket
import sys

for name in sys.argv[1:] or ["courses", "rabbitmq"]:
    try:
        addresses = sorted({info[4][0] for info in socket.getaddrinfo(name, None, socket.AF_INET)})
        print(f"{name:<12} -> {', '.join(addresses)}")
    except socket.gaierror:
        print(f"{name:<12} -> (no such name)")