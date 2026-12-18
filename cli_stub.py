"""InviaCedolini-cli.exe: small console program that runs InviaCedolini.exe --cli and relays its output.

The main exe is a windowed program (no console): Windows shells do not wait for it and it cannot
write to the terminal. This stub is a console program, so `cmd`, PowerShell and scripts wait for it,
see its output and get its exit code. It uses only the standard library to stay small.
"""
import io
import os
import subprocess
import sys
import threading


def _lines(src):
    # Universal newlines turn the child's \r\n into \n, also when split across reads
    return io.TextIOWrapper(src, encoding="utf-8", errors="replace")


def _write(stream, text):
    stream.write(text)
    stream.flush()


def main():
    here = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))
    exe = os.path.join(here, "InviaCedolini.exe")
    if not os.path.exists(exe):
        print(f"InviaCedolini.exe non trovato nella cartella {here}", file=sys.stderr)
        return 1
    # The exe writes UTF-8: decode it and let Python write to the console or the redirect
    for stream in (sys.stdout, sys.stderr):
        if not stream.isatty():
            stream.reconfigure(encoding="utf-8")
    proc = subprocess.Popen([exe, "--cli", *sys.argv[1:]], stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    # Both streams are relayed as they arrive, so progress (stderr) shows during long sends.
    # The results (stdout) come last: stderr lines that arrive after them, like the final
    # "Invio bloccato" message, are held back so they are not mixed into the table.
    results_started = threading.Event()
    held = []

    def relay_out():
        for line in _lines(proc.stdout):
            results_started.set()
            _write(sys.stdout, line)

    def relay_err():
        for line in _lines(proc.stderr):
            # Brief wait: the child flushes the results just before its final message
            if results_started.wait(0.05):
                held.append(line)
            else:
                _write(sys.stderr, line)

    relays = [threading.Thread(target=f, daemon=True) for f in (relay_out, relay_err)]
    for t in relays:
        t.start()
    for t in relays:
        t.join()
    _write(sys.stderr, "".join(held))
    return proc.wait()


if __name__ == "__main__":
    sys.exit(main())
