import json
import time
import tty
import os
import tempfile
import subprocess
import signal
import sys
import atexit
import shutil

td = sp = None


def kill():
    global td, sp
    if sp:
        sp.terminate()
        sp = None
    if td:
        td.cleanup()
        td = None


td = tempfile.TemporaryDirectory(prefix="pointr-")
fifo_path = os.path.join(td.name, "fifo")
os.mkfifo(fifo_path, 0o600)
atexit.register(kill)  # runs on normal exit


def cleanup_and_exit(signum, frame):
    kill()
    sys.exit(1)


for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
    signal.signal(sig, cleanup_and_exit)

sp = subprocess.Popen([
    "/usr/bin/sudo",
    "/usr/bin/python3",
    "pointr.py",
    fifo_path])
tty.setraw(sys.stdin)
print(fifo_path)
time.sleep(1)
try:
    fd = os.open(fifo_path, os.O_WRONLY | os.O_NONBLOCK)
    os.close(fd)
    fh = open(fifo_path, "w")
except:
    sys.exit(1)
a = [0, 0, 0]
while 1:
    char = sys.stdin.read(1)
    print("got char", char)
    if char == 'q':
        kill()
        sys.exit(0)
    if char == 'a':
        a[0] = 1
    if char == 'd':
        a[0] = 2
    if char == 's':
        a[0] = 4
    if char == 'j':
        a[1] = -10
    if char == 'l':
        a[1] = 10
    if char == 'k':
        a[2] = -10
    if char == 'i':
        a[2] = 10
    fh.write(json.dumps(a)+"\n")
    fh.flush()
    a = [0, 0, 0]
