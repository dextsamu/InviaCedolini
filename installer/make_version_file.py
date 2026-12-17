"""Writes build/version_info.txt for PyInstaller --version-file.

ProductName and ProductVersion are required to be identical on every signed binary
(SignPath file metadata restrictions): they come from modules/branding.py and server.py.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from modules.branding import APP_NAME, EXE_NAME  # noqa: E402

with open(os.path.join(ROOT, "server.py"), encoding="utf-8") as f:
    version = re.search(r'^VERSION = "(\d+)\.(\d+)\.(\d+)"', f.read(), re.M).groups()
dotted = ".".join(version)
nums = ", ".join(version + ("0",))

template = f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers=({nums}), prodvers=({nums}), mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('041004b0', [
      StringStruct('CompanyName', 'Samuele Cucurnia'),
      StringStruct('FileDescription', '{APP_NAME}'),
      StringStruct('FileVersion', '{dotted}'),
      StringStruct('InternalName', '{APP_NAME}'),
      StringStruct('LegalCopyright', 'MIT License - Samuele Cucurnia'),
      StringStruct('OriginalFilename', '{EXE_NAME}'),
      StringStruct('ProductName', '{APP_NAME}'),
      StringStruct('ProductVersion', '{dotted}')])]),
    VarFileInfo([VarStruct('Translation', [0x0410, 1200])])
  ]
)
"""
os.makedirs(os.path.join(ROOT, "build"), exist_ok=True)
with open(os.path.join(ROOT, "build", "version_info.txt"), "w", encoding="utf-8") as f:
    f.write(template)
print(f"version_info: {APP_NAME} {dotted}")
