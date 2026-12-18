"""InviaCedolini-cli.exe: small console program that runs InviaCedolini.exe --cli and relays its output.

The main exe is a windowed program (no console): Windows shells do not wait for it and it cannot
write to the terminal. This stub is a console program, so `cmd`, PowerShell and scripts wait for it,
see its output and get its exit code. It uses only the standard library to stay small.

Ctrl+C: the windowed exe does not receive it, so the first Ctrl+C creates the file named in
IBP_CLI_STOP and the send stops after the email in progress; a second Ctrl+C closes it at once.
"""
import io
import os
import subprocess
import sys
import tempfile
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
    stop_file = os.path.join(tempfile.gettempdir(), f"ibp-cli-stop-{os.getpid()}")
    proc = subprocess.Popen([exe, "--cli", *sys.argv[1:]], stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            env=dict(os.environ, IBP_CLI_STOP=stop_file))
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
    try:
        _wait(relays, proc, stop_file)
    finally:
        if os.path.exists(stop_file):
            os.remove(stop_file)
    _write(sys.stderr, "".join(held))
    return proc.wait()


def _wait(relays, proc, stop_file):
    stopping = False
    while any(t.is_alive() for t in relays):
        try:
            for t in relays:
                t.join(0.2)  # short joins: a plain join() would not see Ctrl+C on Windows
        except KeyboardInterrupt:
            if stopping:
                # The one-file exe runs the program in a child process: close the whole tree,
                # or the send would go on in the background
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                proc.kill()
                _write(sys.stderr, "Programma chiuso subito: l'ultima email potrebbe essere partita. "
                                   "Controlla lo Storico prima di ripetere l'invio.\n")
                return
            stopping = True
            open(stop_file, "w").close()
            _write(sys.stderr, "Interruzione: finisco l'email in corso e mi fermo "
                               "(Ctrl+C di nuovo per chiudere subito).\n")


if __name__ == "__main__":
    sys.exit(main())
