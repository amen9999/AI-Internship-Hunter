"""Starts the daily run with the task scheduler of Windows, only when the user asks for it."""

import re
import subprocess
import sys
from pathlib import Path

from job_hunter import config
from job_hunter.errors import HunterError

TASK = "AI Job Hunter"
TIME = re.compile(r"(?:[01]\d|2[0-3]):[0-5]\d")


def is_supported() -> bool:
    return sys.platform == "win32"


def is_active() -> bool:
    return is_supported() and _powershell(f"Get-ScheduledTask -TaskName '{TASK}'") is not None


def start(time: str) -> None:
    """Run every day at this time, or as soon as the computer is on after it."""
    if not TIME.fullmatch(time):
        raise HunterError("The time must look like 09:00.")
    # pythonw has no black window
    python = Path(sys.executable).with_name("pythonw.exe")
    script = (
        f"$action = New-ScheduledTaskAction -Execute {_quoted(python)} -Argument 'main.py auto' "
        f"-WorkingDirectory {_quoted(config.PROJECT_ROOT)}; "
        f"$trigger = New-ScheduledTaskTrigger -Daily -At '{time}'; "
        "$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries "
        "-DontStopIfGoingOnBatteries -RunOnlyIfNetworkAvailable "
        "-ExecutionTimeLimit (New-TimeSpan -Hours 12); "
        f"Register-ScheduledTask -TaskName '{TASK}' -Action $action -Trigger $trigger "
        "-Settings $settings -Force"
    )
    if _powershell(script) is None:
        raise HunterError("Windows refused to plan the daily search.")


def stop() -> None:
    if _powershell(f"Unregister-ScheduledTask -TaskName '{TASK}' -Confirm:$false") is None:
        raise HunterError("Windows refused to stop the daily search.")


def _quoted(path: Path) -> str:
    return "'" + str(path).replace("'", "''") + "'"


def _powershell(script: str) -> str | None:
    """The answer of PowerShell, or None after an error."""
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout if result.returncode == 0 else None
