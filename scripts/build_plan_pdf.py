"""docs/project_plan.md 를 docs/project_plan.pdf 로 변환한다.

markdown -> HTML(SVG 인라인) -> Chrome headless 인쇄.
실행: python scripts/build_plan_pdf.py   (Chrome 또는 Edge 필요, 글꼴 로드에 인터넷 사용)
"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
BROWSERS = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]

CSS = """
@page { size: A4; margin: 16mm 14mm; }
* { box-sizing: border-box; }
body { font-family: 'Gowun Dodum','Malgun Gothic',sans-serif; color:#3B2F2A; font-size:10pt; line-height:1.5; }
h1 { font-family:'Jua','Malgun Gothic',sans-serif; font-size:21pt; margin:0 0 10pt; padding-bottom:8pt; border-bottom:3px solid #B9824F; }
h2 { font-family:'Jua','Malgun Gothic',sans-serif; font-size:14.5pt; margin:14pt 0 5pt; color:#8A5A2B; break-after:avoid; }
h3 { font-size:11.5pt; margin:12pt 0 4pt; break-after:avoid; }
h3 + p { break-after:avoid; }
p, li { margin:3pt 0; } ul, ol { padding-left:16pt; margin:4pt 0; }
table { border-collapse:collapse; width:100%; margin:6pt 0; font-size:9.5pt; break-inside:avoid; }
th { background:#F3EADB; text-align:left; } th, td { border:1px solid #D9CBB6; padding:4pt 6pt; vertical-align:top; }
code, pre { font-family:Consolas,monospace; font-size:9pt; } pre { background:#F6EEDF; padding:8pt; border-radius:6pt; break-inside:avoid; }
.fig { text-align:center; margin:8pt 0; break-inside:avoid; } .fig svg { width:100%; max-width:600px; height:auto; }
.fig.small svg { max-width:480px; }
.fig.mid svg { max-width:500px; }
.fig.wide svg { max-width:680px; }
"""

FONTS = ('<link rel="stylesheet" href="https://fonts.googleapis.com/css2?'
         'family=Gowun+Dodum&family=Jua&display=block">')


def inline_svgs(html: str) -> str:
    def repl(m):
        svg = (DOCS / m.group(2)).read_text(encoding="utf-8")
        svg = re.sub(r'\swidth="\d+"\sheight="\d+"', "", svg, count=1)
        name = m.group(2)
        cls = "fig wide" if "system" in name else "fig small" if any(k in name for k in ("training", "scenario", "classes")) else "fig mid" if "models" in name else "fig"
        return f'<div class="{cls}">{svg}</div>'
    return re.sub(r'<p><img alt="([^"]*)" src="([^"]+)" ?/?></p>', repl, html)


def main():
    md = (DOCS / "project_plan.md").read_text(encoding="utf-8")
    body = markdown.markdown(md, extensions=["tables", "fenced_code"])
    html = f'<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8">{FONTS}<style>{CSS}</style></head><body>{inline_svgs(body)}</body></html>'
    browser = next((b for b in BROWSERS if Path(b).exists()), None)
    if not browser:
        sys.exit("Chrome 또는 Edge를 찾을 수 없습니다.")
    out = DOCS / "project_plan.pdf"
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "plan.html"
        page.write_text(html, encoding="utf-8")
        subprocess.run([browser, "--headless", "--disable-gpu", "--no-pdf-header-footer",
                        "--virtual-time-budget=15000", f"--print-to-pdf={out}", page.as_uri()],
                       check=True, capture_output=True)
    print("saved", out, out.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
