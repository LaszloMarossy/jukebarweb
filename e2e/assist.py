"""Steps only a person can do (Apple Pay, Face ID, a fingerprint): ping the user and wait."""
import subprocess, sys, time


def ping(msg: str) -> None:
    subprocess.run(["osascript", "-e", f'display notification "{msg}" with title "JukeBar test run" sound name "Glass"'],
                   capture_output=True)
    print(f"\n  >>> YOUR TURN: {msg}", flush=True)


def ask_user(msg: str, until=None, timeout: float = 600) -> bool:
    """Ping, then wait for `until()` to turn true (polled) or, without it, for Enter."""
    ping(msg)
    if until is None:
        if sys.stdin.isatty():
            input("      press Enter when done… ")
            return True
        until = lambda: False
    end = time.time() + timeout
    while time.time() < end:
        if until():
            print("      done ✓", flush=True)
            return True
        time.sleep(2)
    print("      timed out ✗", flush=True)
    return False
