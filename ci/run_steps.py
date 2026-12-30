"""재사용 워크플로의 run 단계를 GitHub 밖에서 그대로 돌린다. 어느 단계에서 멈췄는지 돌려준다.

uses 단계(checkout, setup-*)와 서비스(MongoDB)는 하지 않는다. 식은 inputs.<이름> 하나만 안다.
"""

import os
import re
import shutil
import subprocess
from pathlib import Path

import yaml

WORKFLOWS = Path(__file__).resolve().parent.parent / ".github" / "workflows"
BASH = shutil.which("bash")


def run(workflow, folder, temp, inputs=None, want=lambda name: True):
    """want 가 고른 이름의 단계만 돌린다. 성공하면 (None, 글), 실패하면 (멈춘 단계의 이름, 글)."""
    doc = yaml.safe_load((WORKFLOWS / f"{workflow}.yml").read_text(encoding="utf-8"))
    declared = (doc.get("on", doc.get(True))["workflow_call"] or {}).get("inputs", {})
    values = {k: v["default"] for k, v in declared.items()} | (inputs or {})
    unknown = values.keys() - declared.keys()
    if unknown:
        raise ValueError(f"{workflow} 에 없는 입력값: {unknown}")

    def fill(text):
        m = re.fullmatch(r"\$\{\{ inputs\.([\w-]+) \}\}", str(text))
        if m:
            value = values[m[1]]
            return str(value).lower() if isinstance(value, bool) else value
        if "${{" in str(text):
            raise ValueError(f"모르는 식: {text}")
        return str(text)

    (job,) = doc["jobs"].values()
    temp.mkdir(parents=True, exist_ok=True)
    path_file = temp / "github_path"
    path_file.touch()
    log = ""
    for step in job["steps"]:
        if "run" not in step or not want(step["name"]) or fill(step.get("if", "true")) == "false":
            continue
        added = path_file.read_text(encoding="utf-8").split("\n")
        env = os.environ | {k: fill(v) for k, v in {**job.get("env", {}), **step.get("env", {})}.items()}
        env |= {"RUNNER_TEMP": temp.as_posix(), "GITHUB_PATH": path_file.as_posix(), "PYTHONUTF8": "1"}
        env["PATH"] = os.pathsep.join([*filter(None, added), env["PATH"]])
        # GitHub 의 shell: bash 와 같은 옵션
        r = subprocess.run(
            [BASH, "--noprofile", "--norc", "-eo", "pipefail", "-c", step["run"]],
            cwd=folder / values.get("working-directory", "."), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
        )  # fmt: skip
        log += f"## {step['name']} (종료 코드 {r.returncode})\n{r.stdout}{r.stderr}"
        if r.returncode:
            return step["name"], log
    return None, log
