#!/usr/bin/python3
"""Forced command for the deploy SSH key; never invoke a user-supplied shell."""
import os
from pathlib import Path
import re
import subprocess
import sys

command = os.environ.get("SSH_ORIGINAL_COMMAND", "")
match = re.fullmatch(r"deploy ([0-9a-f]{40})", command)
if match:
    os.execv("/usr/bin/sudo", ["sudo", "-n", "/usr/local/sbin/zasor-release", "apply", match[1]])
if command == "status":
    result = subprocess.run(["/usr/bin/systemctl", "is-active", "pro4istka.service"], check=False)
    marker = Path("/var/www/pro4istka/.release-id")
    print("release=" + (marker.read_text().strip() if marker.is_file() else "unrecorded"))
    sys.exit(result.returncode)
print("Only 'deploy <40-character-commit>' and 'status' are allowed.", file=sys.stderr)
sys.exit(1)
