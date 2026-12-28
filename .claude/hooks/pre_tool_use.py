"""PreToolUse: 위험 명령과 민감 파일 접근을 막거나 사용자 확인을 요청한다.

권한 규칙(.claude/settings.json)을 보완하는 문자열 검사다. 우회 방법(변수 조합, 다른 인터프리터 등)을
모두 막지 못하므로 완전한 보안 장치가 아니다. 오류가 나면 아무 결정도 하지 않는다(기본 권한 흐름).
"""
import json
import re
import sys

# 차단: 되돌리기 어렵거나 실험·데이터를 망가뜨리는 명령
DENY = [
    (r"\bgit\s+push\b[^|;&]*(\s--force\b|\s--force-with-lease\b|\s-f\b|\s\+\S)", "Force Push는 금지입니다."),
    (r"\bgit\s+reset\s+--hard\b", "git reset --hard는 금지입니다."),
    (r"\bgit\s+clean\s+-\S*f", "git clean -f는 금지입니다."),
    (r"\brm\s+(-\S*\s+)*-\S*r\S*\s+[\"']?(/|~|\.|\*|C:)[\"']?(\s|$)", "광범위한 재귀 삭제는 금지입니다."),
    (r"\b(rm|del|rmdir|Remove-Item|rd)\b[^|;&]*\b(data|models|outputs|Downloads|\.git)([/\\\s\"']|$)",
     "data·models·outputs·원본 데이터·.git 삭제는 금지입니다."),
    (r"\b(format|diskpart|mkfs)\b", "디스크 명령은 금지입니다."),
]

# 확인 요청: 승인이 필요한 작업
ASK = [
    (r"\bgit\s+(add|commit|push|merge|rebase|reset|init|remote|tag|cherry-pick|revert|stash\s+drop)\b",
     "Git 변경·전송은 사용자 승인이 필요합니다."),
    (r"\bgh\s+(pr\s+(create|merge)|repo\s+(create|edit|delete)|release|secret)\b", "GitHub 변경은 승인이 필요합니다."),
    (r"\b(src[./]train|train_a|train_b|extract_features|preprocess\.py|make_split\.py)\b",
     "학습·전처리·분할 실행은 승인이 필요합니다."),
    (r"\b(vercel|netlify)\b", "배포·외부 서비스 연결은 승인이 필요합니다."),
    (r"\b(pip|pip3|uv|conda)\s+(install|uninstall|remove)\b(?![^|;&]*\s-r\s)", "의존성 변경은 승인이 필요합니다."),
    (r"\bnpm\s+(install|i|uninstall|remove|update)\b\s+\S", "의존성 변경은 승인이 필요합니다."),
    (r"\b(rm|del|rmdir|Remove-Item|rd)\b[^|;&]*\s-\S*r", "재귀 삭제는 승인이 필요합니다."),
]

# 비밀 파일: .env, .env.local 등(.env.example 제외), 키·인증서, SSH 폴더
SECRET = re.compile(r"(^|[/\\\s\"'=])(\.env(\.(?!example\b)[\w.-]+)?|[\w.-]+\.(key|pem)|\.ssh[/\\][^\s\"']*)(?=$|[\s\"';|&)])")
# 순수 조회 명령: 구간마다 이 명령으로 시작하고, 쓰기 리디렉션·명령 치환이 없으면 ASK를 건너뛴다(DENY·비밀 파일 검사는 유지)
READ_ONLY = re.compile(r"^\s*(cd|cat|head|tail|grep|rg|ls|wc|du|df|stat|nl|sort|uniq|cut|pwd|echo|"
                       r"sed\s+-n|git\s+(status|diff|log|show)|find(?![^|;&]*\s-(exec|execdir|ok|okdir|delete|fprint\w*)\b))(\s|$)")


def read_only(cmd):
    if re.search(r">|\$\(|`|<\(|\bsed\b[^|;&]*\s-\S*i", cmd):
        return False
    parts = [p for p in re.split(r"\|\|?|&&|;|\n", cmd) if p.strip()]
    return all(READ_ONLY.match(p) for p in parts)


PROTECTED_DIRS = re.compile(r"(^|[/\\])(data|models|outputs)[/\\]")
RAW_DATA = re.compile(r"반려동물 구분을 위한 동물 영상")


def decide(kind, reason):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": kind,
                                             "permissionDecisionReason": reason}}))  # ASCII 이스케이프: 콘솔 인코딩과 무관
    sys.exit(0)


def main():
    data = json.loads(sys.stdin.buffer.read().decode("utf-8"))  # Windows 기본 인코딩(cp949)이 아닌 UTF-8로 읽는다
    tool, inp = data.get("tool_name", ""), data.get("tool_input", {}) or {}
    if tool in ("Bash", "PowerShell"):
        cmd = inp.get("command", "")
        for pat, why in DENY:
            if re.search(pat, cmd, re.I):
                decide("deny", why)
        if SECRET.search(cmd):
            decide("deny", "비밀 파일(.env, 키)은 명령으로 읽거나 바꾸지 않습니다. .env.example을 쓰세요.")
        if read_only(cmd):
            return
        for pat, why in ASK:
            if re.search(pat, cmd, re.I):
                decide("ask", why)
        return
    path = str(inp.get("file_path") or inp.get("notebook_path") or inp.get("path") or "")
    if not path:
        return
    if SECRET.search(path):
        decide("deny", "비밀 파일(.env, 키)은 열지 않습니다. .env.example을 쓰세요.")
    if tool in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
        if RAW_DATA.search(path):
            decide("deny", "AI Hub 원본은 수정하지 않습니다.")
        if PROTECTED_DIRS.search(path.replace("\\", "/").split("honjaitgae", 1)[-1]):
            decide("ask", "data·models·outputs 변경은 승인이 필요합니다.")


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:  # 훅 오류로 작업이 막히지 않게 한다
        print(f"pre_tool_use hook error: {e}", file=sys.stderr)
        sys.exit(0)
