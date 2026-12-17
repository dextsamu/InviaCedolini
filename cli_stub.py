"""InviaCedolini-cli.exe: small console program that runs InviaCedolini.exe --cli and relays its output.

The main exe is a windowed program (no console): Windows shells do not wait for it and it cannot
write to the terminal. This stub is a console program, so `cmd`, PowerShell and scripts wait for it,
see its output and get its exit code. It uses only the standard library to stay small.
"""
import os
import subprocess
import sys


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
    out, err = proc.communicate()
    sys.stdout.write(out.decode("utf-8", "replace").replace("\r\n", "\n"))
    sys.stdout.flush()  # keep the order: results first, then the error message
    sys.stderr.write(err.decode("utf-8", "replace").replace("\r\n", "\n"))
    return proc.returncode


if __name__ == "__main__":
    sys.exit(main())
