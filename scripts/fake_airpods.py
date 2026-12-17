"""Sends made-up head movement, so you can test the pages without AirPods.
Usage: python3 scripts/fake_airpods.py 127.0.0.1     (with mac_relay.py running)"""
import math
import socket
import struct
import sys
import time

if len(sys.argv) < 2:
    sys.exit(__doc__)
target = (sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 3001)
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)


def osc_string(s):
    b = s.encode() + b"\0"
    return b + b"\0" * (-len(b) % 4)


print(f"Sending head movement to {target[0]}:{target[1]}. Ctrl+C stops.")
start = time.time()
try:
    while True:
        t = time.time() - start
        yaw, pitch, roll = 40 * math.sin(t * 0.8), 12 * math.sin(t * 0.5), 5 * math.sin(t)
        sock.sendto(osc_string("/SceneRotator/ypr") + osc_string(",fff")
                    + struct.pack(">fff", yaw, pitch, roll), target)
        time.sleep(0.04)
except KeyboardInterrupt:
    pass
