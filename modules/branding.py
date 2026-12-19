"""Visible program name. Internal identifiers (data folder, keyring service, scheduled-task
folder, Edge profile) keep the original "InviaBustePaga" so existing data keeps working."""
import sys

APP_NAME = "InviaCedolini"
EXE_NAME = f"{APP_NAME}.exe"
CLI_EXE_NAME = f"{APP_NAME}-cli.exe"
LINUX_EXE_NAME = APP_NAME  # on Linux one binary does both: window, and --cli in a terminal
IS_WINDOWS = sys.platform == "win32"
