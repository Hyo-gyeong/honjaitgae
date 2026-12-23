"""PostToolUse: 방금 수정한 파일 하나만 빠르게 검사한다. 문제가 있으면 exit 2로 Claude에게 알린다.

- .py: 구문 검사(py_compile), ruff가 설치되어 있으면 ruff check
- .ts/.tsx: frontend의 eslint로 해당 파일만 검사(타입 전체 검사·빌드는 CI와 /pre-pr-review에서)
- .json: 문법 검사(주석을 허용하는 tsconfig·jsconfig는 제외), .yml/.yaml: PyYAML이 있으면 문법 검사
"""
import json
import py_compile
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def check(path: Path):
    ext = path.suffix.lower()
    if ext == ".py":
        try:
            py_compile.compile(str(path), doraise=True)
        except py_compile.PyCompileError as e:
            return str(e)
        if shutil.which("ruff"):
            r = subprocess.run(["ruff", "check", "--quiet", str(path)], capture_output=True, encoding="utf-8", errors="replace", timeout=30)
            if r.returncode:
                return r.stdout + r.stderr
    elif ext in (".ts", ".tsx") and "node_modules" not in path.parts:
        eslint = ROOT / "frontend" / "node_modules" / "eslint" / "bin" / "eslint.js"
        if eslint.exists() and ROOT / "frontend" in path.parents:
            r = subprocess.run(["node", str(eslint), str(path)], cwd=ROOT / "frontend",
                               capture_output=True, encoding="utf-8", errors="replace", timeout=60)
            if r.returncode:
                return r.stdout + r.stderr
    elif ext == ".json" and not path.name.startswith(("tsconfig", "jsconfig")):
        try:
            json.loads(path.read_text(encoding="utf-8-sig"))
        except ValueError as e:
            return f"JSON 문법 오류: {e}"
    elif ext in (".yml", ".yaml"):
        try:
            import yaml
        except ImportError:
            return None
        try:
            yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError as e:
            return f"YAML 문법 오류: {e}"
    return None


def main():
    data = json.loads(sys.stdin.buffer.read().decode("utf-8"))  # Windows 기본 인코딩(cp949)이 아닌 UTF-8로 읽는다
    p = (data.get("tool_input") or {}).get("file_path")
    if not p or not Path(p).is_file():
        return
    problem = check(Path(p))
    if problem:
        print(f"{p} 검사 실패:\n{problem.strip()[:3000]}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:  # 검사 도구 문제로 작업이 막히지 않게 한다
        print(f"post_tool_use hook error: {e}", file=sys.stderr)
        sys.exit(0)
