import json
import subprocess

from pathlib import Path


MAKEUP_ROOT = (
    Path.home()
    / "Documents"
    / "coding_projects"
    / "makeup_department"
)

MAKEUP_PYTHON = (
    MAKEUP_ROOT / ".venv" / "Scripts" / "python.exe"
)


def compare_faces(source, candidate, output):
    command = [
        str(MAKEUP_PYTHON),
        "-m",
        "makeup_department.workflow_cli",
        "compare",
        str(Path(source).resolve()),
        str(Path(candidate).resolve()),
        "--out",
        str(Path(output).resolve()),
    ]

    result = subprocess.run(
        command,
        cwd=MAKEUP_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
        timeout=180
    )

    return json.loads(result.stdout)