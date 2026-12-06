"""Run the hash-verified generated API tests in a bounded subprocess."""
from __future__ import annotations

import os
import re
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path


_TEST_RESULT = re.compile(
    r"^(?P<nodeid>tests/test_api\.py::[^\s]+)\s+(?P<status>PASSED|FAILED|SKIPPED|ERROR)\b",
    re.MULTILINE,
)


@dataclass
class APITestResult:
    passed: bool
    return_code: int | None
    stdout: str
    stderr: str
    detail: str
    test_cases: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def run_generated_api_tests(project_dir: Path, timeout_seconds: int = 60) -> APITestResult:
    """Run only tests/test_api.py using the current interpreter and no shell."""
    project = Path(project_dir).resolve(strict=True)
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    # Keep smoke-test writes inside the generated project's own tests folder.
    env["CODECRAFT_DB_PATH"] = str((project / "tests" / "test.sqlite3").resolve())
    command = [sys.executable, "-m", "pytest", "-v", "-p", "no:cacheprovider", "tests/test_api.py"]
    try:
        completed = subprocess.run(
            command,
            cwd=project,
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            shell=False,
            check=False,
        )
        stdout = completed.stdout[-16000:]
        stderr = completed.stderr[-10000:]
        passed = completed.returncode == 0
        combined = stdout + "\n" + stderr
        test_cases = [
            {
                "test_id": match.group("nodeid"),
                "status": match.group("status").lower(),
            }
            for match in _TEST_RESULT.finditer(combined)
        ]
        return APITestResult(
            passed=passed,
            return_code=completed.returncode,
            stdout=stdout,
            stderr=stderr,
            detail="Generated API tests passed." if passed else "Generated API tests failed.",
            test_cases=test_cases,
        )
    except subprocess.TimeoutExpired as exc:
        return APITestResult(
            passed=False,
            return_code=None,
            stdout=(exc.stdout or "")[-16000:] if isinstance(exc.stdout, str) else "",
            stderr=(exc.stderr or "")[-10000:] if isinstance(exc.stderr, str) else "",
            detail=f"Generated API tests exceeded the {timeout_seconds}-second timeout.",
        )
    except OSError as exc:
        return APITestResult(False, None, "", str(exc), f"Could not start generated API tests: {exc}")
