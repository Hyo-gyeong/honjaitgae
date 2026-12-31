"""발표 자료(16:9 슬라이드)와 발표 대본(A4)을 HTML로 만들고 Chrome headless로 PDF를 만든다.

실행: python scripts/build_slides.py   (Chrome 또는 Edge 필요, 글꼴 로드에 인터넷 사용)
결과: docs/presentation/honjaitgae_slides.pdf, docs/presentation/honjaitgae_script.pdf
수치는 모두 docs/development_log.md에 기록한 실측값이다. AI Hub 원본 프레임은 넣지 않는다(재배포 금지).
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "presentation"
CHAR = (ROOT / "frontend" / "public" / "characters").as_uri()
# 결과 화면 캡처(영상 장면 없음). 없으면 6쪽에 그림 칸을 넣지 않는다
DEMO = OUT / "demo_result.png"
BROWSERS = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]
FONTS = ('<link rel="stylesheet" href="https://fonts.googleapis.com/css2?'
         'family=Jua&family=Gowun+Dodum&display=swap">')

# 실측값(2026-12-28, 이 PC i7-6700 CPU 4스레드, 서버·화면도 켜 둔 상태). 10분 30fps 1080x1920 영상,
# backend.app.inference.analyze 전체(MP4 디코딩 포함) 361.4초
LONG_SEC, LONG_ELAPSED = 600, 361.4


def long_text():
    """(영상 길이 대비 속도, 9시간 환산 시간 문자열)"""
    speed = LONG_SEC / LONG_ELAPSED
    m = round(9 * 3600 / speed / 60)
    return speed, f"{m // 60}시간 {m % 60}분"


CSS = """
@page { size: 1280px 720px; margin: 0; }
* { box-sizing: border-box; }
html, body { margin: 0; }
body { font-family: 'Gowun Dodum', 'Malgun Gothic', sans-serif; color: #3B2F2A; background: #FFF9F0; }
.slide { width: 1280px; height: 720px; padding: 64px 80px; position: relative; overflow: hidden; break-after: page;
         display: flex; flex-direction: column; gap: 26px; background: #FFF9F0; }
h1, h2, h3, .t { font-family: 'Jua', 'Malgun Gothic', sans-serif; font-weight: 400; margin: 0; }
h1 { font-size: 76px; line-height: 1.1; color: #9A6232; }
h2 { font-size: 46px; line-height: 1.2; }
h3 { font-size: 28px; }
p, li { font-size: 25px; line-height: 1.55; margin: 0; }
ul { margin: 0; padding-left: 30px; display: flex; flex-direction: column; gap: 10px; }
.lead { font-size: 30px; color: #75665A; }
.muted { color: #75665A; } .sm { font-size: 19px; }
.page { position: absolute; right: 48px; bottom: 30px; font-size: 16px; color: #75665A; }
.char { position: absolute; width: 230px; height: 230px; }
.row { display: flex; gap: 22px; }
.box { flex: 1; background: #FFFFFF; border: 2px solid #EBDCC6; border-radius: 26px; padding: 26px 28px;
       display: flex; flex-direction: column; gap: 10px; }
.box h3 { color: #9A6232; }
.box.mint { border-color: #3DAA8E; background: #DDF3EC; } .box.mint h3 { color: #1B735E; }
.box.lemon { border-color: #F7C948; background: #FFF1C2; }
/* 하루를 2초 칸으로 나눈 줄: 이 서비스의 기본 단위 */
.strip { display: flex; height: 46px; border-radius: 12px; overflow: hidden; border: 2px solid #EBDCC6; }
.strip i { flex: 1 1 0; }
.r { background: #EBD2AE; } .a { background: #3DAA8E; } .h { background: #F7C948; }
.w { background: repeating-linear-gradient(135deg, #F7ECDC 0 5px, #EBDCC6 5px 8px); }
.legend { display: flex; gap: 22px; font-size: 18px; color: #75665A; }
.legend i { display: inline-block; width: 16px; height: 16px; border-radius: 5px; margin-right: 6px; vertical-align: -2px; }
.flow { display: flex; align-items: stretch; gap: 10px; }
.flow div { flex: 1; background: #FFFFFF; border: 2px solid #EBDCC6; border-radius: 20px; padding: 18px 14px; text-align: center; }
.flow b { display: block; font-family: 'Jua'; font-weight: 400; font-size: 25px; color: #9A6232; margin-bottom: 6px; }
.flow span { font-size: 18px; line-height: 1.45; display: block; }
.flow .arrow { flex: 0 0 22px; border: 0; background: none; padding: 0; align-self: center; color: #9A6232; font-size: 26px; }
.big { font-family: 'Jua'; font-size: 64px; color: #9A6232; line-height: 1; }
table { border-collapse: collapse; width: 100%; font-size: 23px; }
th { text-align: left; font-weight: 400; color: #75665A; font-size: 19px; padding: 8px 12px; border-bottom: 2px solid #EBDCC6; }
td { padding: 11px 12px; border-bottom: 1px solid #EBDCC6; }
td.n, th.n { text-align: right; font-variant-numeric: tabular-nums; }
.step { display: grid; grid-template-columns: 56px 1fr auto; gap: 18px; align-items: center; padding: 7px 0;
        border-bottom: 1px solid #EBDCC6; }
.step .no { width: 50px; height: 50px; border-radius: 50%; background: #9A6232; color: #fff; font-family: 'Jua'; font-size: 26px;
            display: flex; align-items: center; justify-content: center; }
.step p { font-size: 23px; line-height: 1.4; } .step .sm { display: block; }
.step .tm { font-size: 20px; color: #75665A; }
.note { font-size: 18px; color: #75665A; }
.hist { font-size: 17px; } .hist th { font-size: 16px; padding: 6px 10px; } .hist td { padding: 7px 10px; line-height: 1.4; vertical-align: top; }
.hist td:first-child { font-family: 'Jua'; color: #9A6232; white-space: nowrap; } .hist td.pick { color: #1B735E; font-weight: 700; }
.tag { display: inline-block; padding: 4px 14px; border-radius: 999px; background: #FFF1C2; border: 1.5px solid #F7C948;
       font-size: 18px; }
"""


def strip(n=150, seed=3):
    """표지용 하루 줄. 쉬는 자세가 길게, 움직임은 짧게 이어지는 모양(실제 기록이 아닌 그림)."""
    import random
    rng = random.Random(seed)
    out, k = [], 0
    while k < n:
        u = rng.random()
        cls, ln = ("r", rng.randint(3, 9)) if u < .55 else ("a", rng.randint(1, 4)) if u < .85 \
            else ("h", rng.randint(1, 2)) if u < .95 else ("w", rng.randint(6, 10))
        out += [f'<i class="{cls}"></i>'] * ln
        k += ln
    return '<div class="strip" aria-hidden="true">' + "".join(out[:n]) + "</div>"


LEGEND = ('<div class="legend"><span><i class="r"></i>쉬는 자세</span><span><i class="a"></i>움직임</span>'
          '<span><i class="h"></i>판단 보류</span><span><i class="w"></i>이탈(산책 등)</span></div>')


def demo_box():
    """6쪽 오른쪽 칸: 결과 화면 예시 캡처"""
    if not DEMO.exists():
        print("demo_result.png가 없어 6쪽 예시 화면을 넣지 않았습니다.")
        return ""
    return (f'<div class="box mint" style="flex:1.3"><h3>예시 화면</h3>'
            f'<img src="{DEMO.as_uri()}" style="width:100%;max-height:430px;object-fit:contain;border-radius:12px;border:1px solid #EBDCC6" alt="결과 화면 예시">'
            f'<p class="sm muted">결과는 올린 영상마다 다릅니다.</p></div>')


def slides():
    speed, nine = long_text()
    pages = []
    pages.append(f"""
<section class="slide" style="justify-content:center">
  <img class="char" src="{CHAR}/shiba_smile.png" style="right:90px;top:70px" alt="">
  <p class="lead">혼자 있는 반려견의 하루를 2초 단위 기록으로</p>
  <h1>혼자있개</h1>
  <p style="max-width:780px">집을 비운 동안 찍은 영상을 올리면, 반려견이 무엇을 하며 지냈는지<br>13가지 행동으로 기록하고 하루·평균 리포트로 보여 줍니다.</p>
  <div style="margin-top:30px">{strip()}</div>{LEGEND}
  <p class="sm muted">위 줄은 서비스가 만드는 기록의 모양을 보여 주는 그림입니다.</p>
</section>""")
    pages.append(f"""
<section class="slide">
  <h2>출근한 9시간, 우리 개는 뭘 했을까</h2>
  <div class="row">
    <div class="box"><h3>실시간으로 볼 수 없다</h3><p>펫캠 앱은 켜 두지만, 근무 중에 계속 들여다볼 수는 없습니다.</p></div>
    <div class="box"><h3>돌려 보기엔 너무 길다</h3><p>9시간 녹화를 처음부터 다시 볼 시간은 없습니다. 대부분 그냥 지워집니다.</p></div>
    <div class="box"><h3>평소와 다른지 모른다</h3><p>하루만 봐서는 오늘이 평소보다 활발했는지, 어떤 행동이 늘었는지 알 수 없습니다.</p></div>
  </div>
  <p class="lead">그래서 영상은 기계가 보고, 보호자는 요약과 변화만 확인하게 합니다.</p>
  <img class="char" src="{CHAR}/shiba_puzzled.png" style="right:90px;bottom:60px;width:180px;height:180px" alt="">
</section>""")
    pages.append("""
<section class="slide">
  <h2>혼자있개가 하는 일</h2>
  <div class="row">
    <div class="box"><h3>영상 → 2초 기록</h3><p>MP4를 올리면 2초마다 13가지 행동 중 하나로 판정합니다. 애매하면 판단을 미룹니다.</p></div>
    <div class="box"><h3>보호자가 바로잡기</h3><p>틀린 칸은 직접 고치고, 산책처럼 집에 없던 구간은 분석에서 뺍니다.</p></div>
  </div>
  <div class="row">
    <div class="box mint"><h3>기간·평균 리포트</h3><p>하루·주간·월간 리포트와 일·월·년 평균을 그래프로 봅니다.</p></div>
    <div class="box lemon"><h3>평소와 다른 점 요약</h3><p>고른 날을 평균과 비교해 늘거나 줄어든 행동을 문장으로 알려 줍니다. 진단은 하지 않습니다.</p></div>
  </div>
</section>""")
    pages.append("""
<section class="slide">
  <h2>영상이 기록이 되는 과정</h2>
  <div class="flow">
    <div><b>1초에 5장</b><span>영상에서 학습 데이터와 같은 간격으로 사진을 뽑습니다</span></div><div class="arrow">›</div>
    <div><b>개 찾기</b><span>YOLO11n이 사진마다 개의 위치를 찾습니다</span></div><div class="arrow">›</div>
    <div><b>8장 묶음</b><span>연속 8장(1.6초)에서 개가 있는 영역만 잘라 붙입니다</span></div><div class="arrow">›</div>
    <div><b>행동 판정</b><span>R(2+1)D-18이 움직임까지 보고 13가지 행동 확률을 냅니다</span></div><div class="arrow">›</div>
    <div><b>2초 칸</b><span>칸마다 확률을 모으고, 40% 미만이면 판단 보류로 둡니다</span></div>
  </div>
  <div class="row">
    <div class="box"><h3>학습 데이터</h3><p>AI Hub 반려동물 행동 영상 중 개·실내 영상만 썼습니다. 견종·성별·나이·중성화 조합이 겹치지 않게 학습과 평가를 나눴습니다.</p></div>
    <div class="box"><h3>영상은 남기지 않습니다</h3><p>분석이 끝나면 올린 영상 파일은 지우고, 2초 칸 기록만 저장합니다.</p></div>
  </div>
</section>""")
    pages.append("""
<section class="slide" style="gap:14px">
  <h2>모델을 고른 과정</h2>
  <table class="hist">
    <tr><th>단계</th><th>비교한 것</th><th>결과 (조정 세트)</th><th>결정</th></tr>
    <tr><td>개 찾기</td><td>SSDLite320, YOLO11n 640·320, YOLO11n ONNX 320, YOLOX-Nano</td><td>ONNX 320이 mAP50 0.918, 장당 16ms로 가장 정확하고 빠름. 개만 인정·점수 0.10으로 개 없는 사진 오검출 145장 중 91장 → 15장</td><td class="pick">YOLO11n ONNX 320</td></tr>
    <tr><td>사진 한 장씩</td><td>ResNet18 기본 / 과적합 방지 / 앞 2장 제외</td><td>Macro F1 0.368 / 0.383 / 0.364 (7,088영상)</td><td>과적합 방지 (이전 서비스)</td></tr>
    <tr><td>사진 순서</td><td>ResNet18 특징 + GRU / 특징 평균</td><td>Macro F1 0.346 / 0.350 (시드 3개 평균). 순서를 봐도 나아지지 않음</td><td>GRU 제외</td></tr>
    <tr><td>영상 모델</td><td>R(2+1)D-18, 사진마다 따로 자르기</td><td>묶음을 만든 457영상에서 Macro F1 +0.039, 돌기 정답 0 → 7개. 650영상 중 193개는 묶음을 못 만듦</td><td>자르는 방식 개선</td></tr>
    <tr><td>자르는 방식</td><td>사진마다 따로 / 8장을 한 영역으로 / 전체 화면</td><td>입력을 만든 영상 457 / 557 / 633. 전체 화면은 개가 작게 보임(112px 중 55px)</td><td>8장을 한 영역으로</td></tr>
    <tr><td>관절 모델</td><td>ST-GCN (정답 관절로 시험)</td><td>같은 558영상에서 Macro F1 0.352, 영상 모델 0.422보다 낮음. 관절을 찾는 모델이 따로 필요</td><td>보류</td></tr>
    <tr><td>묶음 고르기</td><td>4장 간격 / 1장 간격 / 4장 간격 + 구간 마지막 8장</td><td>Macro F1 0.401 / 0.399(시간 약 3배) / 0.414 (650영상)</td><td class="pick">마지막 방식 (현재 서비스)</td></tr>
  </table>
  <p class="note">단계마다 비교한 영상 수가 달라 수치는 같은 줄 안에서만 비교합니다. 모두 학습에 쓰지 않은 조정 세트 결과입니다. 최종 모델은 따로 남겨 둔 Validation 4,188영상으로 평가했습니다(9쪽).</p>
</section>""")
    pages.append(f"""
<section class="slide">
  <h2>시연 1 · 영상 하나가 기록이 되기까지</h2>
  <div class="row">
    <div class="box"><h3>보여 줄 것</h3><ul>
      <li>홈에서 촬영한 날을 고르고 MP4를 올립니다.</li>
      <li>분석이 끝나면 2초 칸 타임라인과 칸별 상위 3개 행동 확률이 나옵니다.</li>
      <li>확신이 낮은 칸은 판단 보류, 개가 보이지 않는 칸은 판정 불가로 따로 칠합니다.</li></ul></div>
    {demo_box()}
  </div>
</section>""")
    pages.append(f"""
<section class="slide">
  <h2>시연 2 · 하루가 쌓이면 보이는 것</h2>
  <div class="row">
    <div class="box"><h3>기간 리포트</h3><p>날짜별로 쉬기·움직임·보류 시간을 쌓은 막대와, 행동별 1시간당 횟수를 지난 기간과 나란히 봅니다.</p></div>
    <div class="box"><h3>평균</h3><p>최근 30일 하루 평균, 올해 달별 평균, 올해 전체 평균을 그래프와 표로 봅니다.</p></div>
    <div class="box lemon"><h3>날짜 비교</h3><p>고른 날을 직전 30일·이번 달·올해 평균과 비교하고, 평소와 다른 점을 캐릭터가 요약합니다.</p></div>
  </div>
  <div class="box"><h3>특이점 규칙</h3><p class="sm">① 직전 7일 평균보다 1.5배 이상 늘거나 절반 이하로 줄어든 행동<br>② 3일 연속 평균보다 많은 행동<br>③ 움직인 시간 비율이 30일 평균과 10%p 이상 차이<br>분석 10분 미만인 날은 판단하지 않습니다.</p></div>
  <img class="char" src="{CHAR}/shiba_puzzled.png" style="right:60px;top:40px;width:150px;height:150px" alt="">
</section>""")
    pages.append("""
<section class="slide">
  <h2>시연 3 · 보호자의 수정이 모델 개선 자료가 됩니다</h2>
  <div class="row">
    <div class="box"><h3>보호자 화면</h3><p>틀린 칸을 고치면 리포트는 고친 값으로 다시 계산됩니다. 필요 없는 기록은 확인 창을 거쳐 지울 수 있습니다.</p></div>
    <div class="box mint"><h3>관리자 화면</h3><p>여러 보호자가 같은 방향으로 고친 행동 쌍(예: 엎드리기 → 눕기)은 모델이 헷갈리는 행동으로 모읍니다. AI가 70% 이상 확신했는데 고쳐진 칸, 같은 칸을 여러 번 번복한 수정도 따로 봅니다.</p></div>
  </div>
  <p class="note">시연의 관리자 데이터는 가상 보호자 8명의 시뮬레이션 수정 보고입니다.</p>
</section>""")
    pages.append("""
<section class="slide">
  <h2>지금 모델의 수준</h2>
  <table>
    <tr><th>영상 단위 결과</th><th class="n">맞힘</th><th class="n">틀림</th><th class="n">판단 보류</th><th class="n">판정 불가</th><th class="n">Macro F1</th></tr>
    <tr><td><b>최종 평가 Validation 4,188영상</b></td><td></td><td></td><td></td><td></td><td></td></tr>
    <tr><td>현재 서비스: 통합 크롭 R(2+1)D-18</td><td class="n">1,779</td><td class="n">422</td><td class="n">1,931</td><td class="n">56</td><td class="n">0.488</td></tr>
    <tr><td>이전: 프레임별 ResNet18</td><td class="n">1,278</td><td class="n">408</td><td class="n">2,487</td><td class="n">15</td><td class="n">0.384</td></tr>
    <tr><td><b>모델 선택용 조정 세트 650영상</b></td><td></td><td></td><td></td><td></td><td></td></tr>
    <tr><td>현재 서비스: 통합 크롭 R(2+1)D-18</td><td class="n">218</td><td class="n">159</td><td class="n">186</td><td class="n">87</td><td class="n">0.414</td></tr>
    <tr><td>이전: 프레임별 ResNet18</td><td class="n">160</td><td class="n">106</td><td class="n">379</td><td class="n">5</td><td class="n">0.333</td></tr>
  </table>
  <ul>
    <li>학습과 모델 선택에 쓰지 않은 Validation에서 판정한 2,201개 중 1,779개(81%)를 맞혔습니다.</li>
    <li>엎드리기는 74%로 가장 잘 맞혔고, 몸 털기는 6%로 다음 단계에서 집중해서 보강할 부분입니다.</li>
    <li>확신이 낮은 46%는 판단을 미룹니다. 보류를 줄이는 것도 다음 단계 목표입니다.</li>
  </ul>
</section>""")
    speed, nine = long_text()
    pages.append(f"""
<section class="slide">
  <h2>한계와 다음 단계</h2>
  <div class="row">
    <div class="box"><h3>정확도</h3><p><b>부족</b> 몸 털기·돌기 같은 짧은 움직임<br><b>보완</b> 동작 구간 재학습·데이터 보강<br><b>효과</b> 오판과 보류가 줄어 리포트를 더 믿을 수 있습니다</p></div>
    <div class="box"><h3>속도</h3><p><b>부족</b> CPU로 9시간 영상에 약 {nine}(계산값)<br><b>보완</b> 가벼운 실행 형식(ONNX)과 GPU 서버<br><b>효과</b> 귀가 후 바로 하루 리포트를 볼 수 있습니다</p></div>
    <div class="box"><h3>서버</h3><p><b>부족</b> 이 PC에서 돌고 터널로 연결<br><b>보완</b> 기록 저장소와 분석 작업을 클라우드로 이전<br><b>효과</b> 언제든, 여러 보호자가 함께 쓸 수 있습니다</p></div>
  </div>
</section>""")
    pages.append(f"""
<section class="slide" style="justify-content:center;align-items:center;text-align:center">
  <img src="{CHAR}/shiba_smile.png" style="width:220px;height:220px" alt="">
  <h1>감사합니다</h1>
  <p class="lead">혼자있개 · 질문 받겠습니다</p>
</section>""")
    n = len(pages)
    return [p.replace("</section>", f'<span class="page">{i} / {n}</span></section>', 1) for i, p in enumerate(pages, 1)]


SCRIPT_CSS = """
@page { size: A4; margin: 16mm 15mm; }
body { font-family: 'Gowun Dodum', 'Malgun Gothic', sans-serif; color: #3B2F2A; font-size: 10.5pt; line-height: 1.6; }
h1 { font-family: 'Jua'; font-weight: 400; font-size: 22pt; color: #9A6232; margin: 0 0 4pt; }
h2 { font-family: 'Jua'; font-weight: 400; font-size: 14pt; color: #8A5A2B; margin: 16pt 0 4pt; break-after: avoid; }
h3 { font-size: 11pt; margin: 10pt 0 2pt; break-after: avoid; }
p, li { margin: 2pt 0; } ul, ol { padding-left: 16pt; margin: 3pt 0; }
.say { background: #FFF9F0; border-left: 3px solid #B9824F; padding: 6pt 10pt; margin: 4pt 0; break-inside: avoid; white-space: pre-line; }
.key { color: #8A5A2B; font-weight: 700; margin: 2pt 0; break-after: avoid; }
.muted { color: #75665A; } table { border-collapse: collapse; width: 100%; font-size: 9.5pt; margin: 4pt 0; }
th, td { border: 1px solid #EBDCC6; padding: 4pt 6pt; text-align: left; } th { background: #F7ECDC; font-weight: 400; }
"""


def script():
    speed, nine = long_text()
    return f"""
<h1>혼자있개 발표 대본</h1>
<p class="muted">쪽마다 '핵심'은 그 쪽에서 꼭 전할 한 문장이고, 큰따옴표 안은 그대로 읽어도 되는 문장입니다. 첫 문장에 결론을 말하고 뒤에서 풀어 설명하는 순서입니다. 수치는 모두 실측값이고, 계산값은 계산값이라고 말합니다.</p>

<h2>발표 전 준비 (발표 30분 전)</h2>
<ol>
<li>터미널 1: <code>cd C:\\Users\\Woori\\Desktop\\honjaitgae</code> → <code>.venv\\Scripts\\activate</code> → <code>uvicorn backend.app.main:app --port 8000</code></li>
<li>터미널 2: <code>ngrok http --url=december-devotee-bright.ngrok-free.dev 8000</code> (발표 내내 켜 둡니다. 절전 모드는 끕니다.)</li>
<li>브라우저에서 <code>https://honjaitgae.vercel.app</code>을 열고 Google로 로그인합니다. 설정에서 이름이 '깨봉이'인지 확인합니다.</li>
<li>리포트 → 평균, 날짜 비교 탭을 한 번씩 열어 둡니다. 서버를 켠 뒤 처음 열 때만 1년치를 모으느라 약 5초 걸립니다.</li>
<li>관리자 탭에 관리자 비밀번호를 넣어 둡니다(탭을 닫으면 다시 넣어야 합니다).</li>
<li>시연 영상: <code>C:\\Users\\Woori\\Desktop\\honjaitgae\\outputs\\demo_videos\\TURN_dog-turn-079751.mp4</code>(예비: SIT, FEETUP, WALKRUN 같은 폴더).</li>
</ol>

<h2>1쪽 · 표지 (20초)</h2>
<p class="key">핵심: 누가, 무엇을 만들었는지</p>
<div class="say">"안녕하세요. 혼자있개 서비스 발표자 신효경입니다. 저는 보호자가 집을 비운 동안 반려견이 무엇을 하며 지냈는지 알려 주는 서비스, 혼자있개를 만들었습니다. 영상을 올리면 반려견의 행동을 2초 단위로 기록하고, 그 기록을 리포트로 보여 드립니다."</div>

<h2>2쪽 · 문제 (40초)</h2>
<p class="key">핵심: 집을 비운 동안 반려견이 어떻게 지냈는지 알 방법이 없다</p>
<div class="say">"저는 집을 비운 사이 반려견이 어떻게 지냈는지 알 수 없다는 문제를 풀고 싶어서 이 서비스를 만들었습니다. 출근하면 보통 9시간 정도 집을 비우게 되는데요, 평소에 이런 문제가 있습니다.
첫째, 펫캠을 켜 두어도 일하는 중에는 계속 들여다볼 수 없습니다.
둘째, 퇴근하고 9시간 녹화를 처음부터 돌려 볼 시간도 없어서, 대부분 그냥 지워집니다.
셋째, 하루만 봐서는 오늘이 평소보다 활발했는지, 어떤 행동이 늘었는지 알기 어렵습니다.
그래서 영상은 기계가 대신 보고, 보호자는 요약과 변화만 확인하면 되도록 만들었습니다."</div>

<h2>3쪽 · 하는 일 (50초)</h2>
<p class="key">핵심: 기록하고, 바로잡고, 모아 보고, 다른 점을 알려 준다</p>
<div class="say">"혼자있개가 하는 일은 크게 네 가지입니다. 영상을 행동 기록으로 바꾸고, 보호자가 틀린 기록을 바로잡고, 기록을 기간별 리포트와 평균으로 보여 주고, 평소와 다른 점을 문장으로 요약합니다.<!-- 조금 더 구체적으로 말씀드리겠습니다. -->
먼저, 영상을 올리면 2초마다 13가지 행동 중 하나로 판정합니다. 확신이 낮은 칸은 억지로 정하지 않고 '판단 보류'로 남깁니다.
다음으로, 보호자가 틀린 칸을 고치면 리포트가 고친 값으로 다시 계산됩니다. 산책처럼 집에 없던 시간은 분석에서 뺄 수 있습니다.
마지막으로, 고른 날을 평균과 비교해서 '몸 긁기가 평소보다 많았어요'처럼 알려 드립니다. 다만 진단은 하지 않고, 확인해 보시라는 관찰 정보까지만 드립니다."</div>

<h2>4쪽 · 영상이 기록이 되는 과정 (40초)</h2>
<p class="key">핵심: 영상은 다섯 단계를 거쳐 2초 기록이 되고, 영상 자체는 남기지 않는다</p>
<div class="say">"영상은 다섯 단계를 거쳐 기록이 됩니다.
먼저 학습 데이터와 같게 1초에 5장씩 사진을 뽑습니다. 그다음 YOLO11n 모델이 사진마다 개의 위치를 찾고, 연속 8장, 약 1.6초 분량에서 개가 있는 영역만 잘라 냅니다. 이 묶음을 R(2+1)D-18 모델이 보고, 자세뿐 아니라 움직임까지 고려해 13가지 행동의 확률을 냅니다. 마지막으로 2초 칸마다 확률을 모아 판정하고, 가장 높은 확률이 40%가 안 되면 판단을 미룹니다.
학습에는 AI Hub 반려동물 행동 영상 중 실내에서 찍은 개 영상만 썼고, 견종·성별·나이·중성화 조합이 학습과 평가에 겹치지 않게 나눴습니다. 그리고 분석이 끝나면 올린 영상은 지우고 기록만 남깁니다."</div>

<h2>5쪽 · 모델을 고른 과정 (30초)</h2>
<p class="key">핵심: 지금 조합은 단계마다 후보를 비교해서 고른 결과다</p>
<div class="say">"지금의 모델 조합은 단계마다 후보를 비교해서 고른 결과입니다.
개를 찾는 모델은 다섯 가지를 비교해, 가장 정확하고 빠른 YOLO11n을 골랐습니다.
행동을 판정하는 모델은 사진을 한 장씩 보는 ResNet18, 사진 순서를 보는 GRU, 관절 위치를 보는 ST-GCN, 영상 모델인 R(2+1)D-18을 시험했고, 움직임을 함께 보는 R(2+1)D-18이 가장 나았습니다.
그 뒤 두 가지를 더 바꿨습니다. 개 영역을 사진마다 따로 자르지 않고 8장을 한 영역으로 자르게 했고, 묶음은 4장 간격으로 고르되 구간 마지막 8장도 함께 쓰게 했습니다."</div>
<p class="muted">표는 다 읽지 않습니다. 질문이 나오면 해당 줄을 짚어 답합니다. 줄마다 비교한 영상 수가 달라 다른 줄의 수치끼리는 비교하지 않습니다.</p>

<h2>시연 진행 순서 (슬라이드 없음, 보고 따라 하기)</h2>
<p class="muted">5쪽을 마치고 이 말로 시연으로 넘어갑니다. 시연마다 해당 슬라이드(6·7·8쪽)를 5초쯤 띄워 무엇을 볼지 알린 뒤 브라우저로 넘어갑니다. 화면을 옮기는 순서와 할 말은 6~8쪽 대본을 봅니다.</p>
<div class="say">"지금부터 영상 분석, 기록 고치기, 리포트, 관리자 화면 순서로 직접 보여 드리겠습니다."</div>

<h2>6쪽 · 시연 1: 영상 하나가 기록이 되기까지</h2>
<p class="key">핵심: 영상 하나를 올리면 바로 2초 단위 기록이 나오고, 틀린 칸은 보호자가 고친다</p>
<div class="say">"영상 하나를 올리면 바로 2초 단위 기록이 나옵니다. 제자리에서 도는 영상으로 보여 드리겠습니다."</div>
<ol>
<li>슬라이드 6쪽을 5초쯤 띄우고 위 말을 한 뒤 브라우저로 넘어갑니다.</li>
<li>홈에서 촬영한 날을 오늘로 두고 TURN 영상을 끌어다 놓은 뒤 '분석 시작'을 누릅니다.</li>
<li>결과 화면: "2초 칸마다 판정이 나왔습니다. 칸을 누르면 가능성이 높은 행동 3개와 확률이 보입니다." 사전 확인 결과는 돌기 94%입니다.</li>
<li>"노란 칸은 확신이 낮아 판단을 미룬 칸, 점무늬 칸은 개가 화면에 없어 판정할 수 없는 칸입니다. 마지막 0.2~0.4초는 8장 묶음을 만들 수 없어 판정 불가로 나옵니다."</li>
<li>칸 하나를 눌러 다른 행동으로 바꾸고 저장합니다. "보호자가 고친 값은 리포트에 바로 반영되고, 관리자 화면에도 모입니다."</li>
</ol>

<h2>7쪽 · 시연 2: 하루가 쌓이면 보이는 것</h2>
<p class="key">핵심: 기록이 쌓이면 평소 모습과 평소와 다른 날이 보인다</p>
<div class="say">"기록이 쌓이면 반려견의 평소 모습과, 평소와 다른 날이 보입니다. 1년치 시뮬레이션 기록으로 보여 드리겠습니다."</div>
<ol>
<li>슬라이드 7쪽을 5초쯤 띄우고 위 말을 한 뒤 브라우저로 넘어갑니다.</li>
<li>리포트 → 주간: "이번 주와 지난주를 날짜별 막대와 행동별 막대로 비교합니다. 영상 길이가 날마다 달라서 1시간당 횟수로 맞춥니다."</li>
<li>평균 탭 → 일 평균(기준일 2026-12-27): "최근 30일 동안 하루하루가 어땠는지 추이로 봅니다." 월 평균: 아래 '행동별 월 평균' 표의 걷기·뛰기 줄을 가리킵니다. "진한 칸일수록 그 행동이 다른 달보다 많았던 달입니다. 걷기·뛰기 줄을 보시면 4월과 10월이 가장 진합니다. 1시간당 17번쯤 걷거나 뛰었고, 가장 적은 1월은 10번쯤입니다. 이렇게 달마다 활동이 어떻게 달라지는지 볼 수 있습니다." 년 평균: "올해 하루를 어떤 행동으로 보냈는지 구성으로 봅니다."</li>
<li>날짜 비교 탭 → 2026-12-27: "이날은 몸 긁기가 직전 7일 평균보다 많았다고 요약해 줍니다. 진단하지 않고 '살펴보세요'까지만 말합니다." 다른 날(예: 12-22)을 골라 "평소와 비슷한 하루"도 보여 줍니다.</li>
<li>화면 아래 작은 글씨를 가리킵니다: "이 기간이 시뮬레이션 기록이라는 표시입니다."</li>
</ol>

<h2>8쪽 · 시연 3: 관리자 화면</h2>
<p class="key">핵심: 보호자가 고친 기록은 모델이 어디서 헷갈리는지 알려 주는 자료가 된다</p>
<p>슬라이드 8쪽을 5초쯤 띄운 뒤 브라우저의 관리자 화면으로 넘어가 아래 말을 합니다.</p>
<div class="say">"보호자가 고친 기록은 모델이 어디서 헷갈리는지 알려 주는 자료가 됩니다. 여러 보호자가 엎드리기를 눕기로 고친 것처럼 같은 방향의 수정이 모이면, 모델이 헷갈리는 행동으로 묶어서 보여 줍니다. AI가 70% 이상 확신했는데 고쳐진 칸이나, 같은 칸을 여러 번 바꾼 수정도 따로 모읍니다. 이 자료는 다음에 다시 학습할 때 보강할 행동을 고르는 데 씁니다. 여기 데이터는 가상 보호자 8명의 시뮬레이션입니다."</div>

<h2>9쪽 · 지금 모델의 수준 (40초)</h2>
<p class="key">핵심: 한 번도 쓰지 않은 영상으로 최종 평가했고, 판정한 영상의 81%를 맞혔다. 짧은 움직임은 다음 단계에서 보완한다</p>
<div class="say">"현재 모델은 학습에 한 번도 쓰지 않은 영상에서도 판정한 영상의 81%를 맞혔습니다.
모델을 고를 때는 650개 조정 영상을 썼고, 여기서 현재 모델은 218개, 이전 모델은 160개를 맞혔습니다.
그다음 학습과 모델 선택에 전혀 쓰지 않은 Validation 영상 4,188개로 최종 평가를 했습니다. 현재 모델은 1,779개를 맞혔고, 판정한 2,201개 중에서는 81%가 정답이었습니다. 이전 모델은 1,278개였고, 행동별 성능을 고르게 보는 Macro F1도 0.38에서 0.49로 올랐습니다.
행동별로는 엎드리기가 74%로 가장 잘 맞았고, 몸 털기는 6%에 그쳐 짧은 움직임은 앞으로 보강할 부분입니다.
그리고 확신이 낮은 영상은 틀린 기록을 남기지 않도록 판단을 미룹니다. 이런 영상이 46%여서, 판단 보류를 줄이는 것도 다음 단계의 목표입니다."</div>

<h2>10쪽 · 한계와 다음 단계 (40초)</h2>
<p class="key">핵심: 일정과 서버 범위 안에서 지금 형태로 만들었고, 정확도·속도·서버는 보완해서 더 발전시킬 수 있다</p>
<div class="say">"이번에는 주어진 일정과 사용할 수 있는 서버 범위 안에서 지금의 형태로 개발했습니다. 앞으로 보완할 부분은 정확도, 속도, 서버 세 가지입니다.
첫째, 정확도입니다. 최종 평가에서 현재 모델은 몸 털기나 돌기처럼 짧은 움직임을 구분하는 데 한계가 있었습니다. 동작이 보이는 구간만 골라 다시 학습하고 데이터를 보강하면, 오판과 판단 보류가 줄어 보호자가 리포트를 더 신뢰할 수 있을 것으로 기대합니다.
둘째, 속도입니다. 지금은 CPU로 분석해서 9시간 영상에 약 {nine}이 걸리는 것으로 계산됩니다. 가벼운 실행 형식인 ONNX와 GPU 서버를 적용하면 처리 시간이 줄어, 보호자가 귀가한 뒤 바로 하루 리포트를 확인할 수 있을 것으로 기대합니다.
셋째, 서버입니다. 현재 분석 서버는 개인 PC에서 실행되고 있습니다. 기록 저장소와 분석 작업을 클라우드로 옮기면, 시간과 장소에 관계없이 여러 보호자가 동시에 이용할 수 있는 서비스로 확장할 수 있습니다."</div>

<h2>11쪽 · 감사합니다</h2>
<div class="say">"지금까지 혼자있개 발표를 들어 주셔서 감사합니다. 질문이 있으신 분들은 질문 부탁드립니다."</div>
<h2>예상 질문과 답</h2>
<table>
<tr><th>질문</th><th>답</th></tr>
<tr><td>9시간 영상을 실제로 분석해 봤나요?</td><td>아니요. 10분 영상 분석에 {LONG_ELAPSED:.0f}초(영상 길이의 약 {LONG_ELAPSED / LONG_SEC:.0%})가 걸렸고, 9시간은 같은 비율로 계산한 약 {nine}입니다. 긴 실제 녹화 검증은 다음 단계입니다.</td></tr>
<tr><td>리포트 데이터는 진짜인가요?</td><td>발표용 시뮬레이션입니다. 이름이 [시뮬레이션]으로 시작하고 화면 아래에 안내가 붙습니다. 분석 기능은 실제 영상으로 시연했습니다.</td></tr>
<tr><td>정확도가 낮지 않나요?</td><td>최종 평가 4,188개 영상에서 판정한 영상의 81%를 맞혔고, 확신이 낮으면 판단을 미뤄 틀린 기록을 줄입니다. 보호자 수정을 모아 약한 행동을 보강할 계획입니다.</td></tr>
<tr><td>다른 모델은 안 써 봤나요?</td><td>5쪽 표처럼 개 찾기 5종, 사진 한 장 모델, GRU, 관절 모델(ST-GCN), 자르는 방식 3가지, 묶음 고르는 방식 3가지를 같은 조정 세트에서 비교했습니다. 관절 모델은 관절을 찾는 모델이 따로 필요해 보류했습니다.</td></tr>
<tr><td>최종 성능은요?</td><td>학습과 모델 선택에 한 번도 쓰지 않은 Validation 영상 4,188개로 평가했습니다. 정답 1,779개(42%), Macro F1 0.49이고, 판정한 영상 중 81%가 정답이었습니다. AI Hub 실내 영상 기준이라 실제 홈캠 영상 평가는 다음 단계에서 진행합니다.</td></tr>
<tr><td>실제 집 영상에서도 그만큼 맞히나요?</td><td>Validation은 AI Hub가 행동별로 잘라 둔 영상이라 홈캠 영상과 조건이 다릅니다. 실제 영상에 정답을 달아 평가하는 것은 다음 단계에서 진행합니다.</td></tr>
<tr><td>영상이 서버에 남나요?</td><td>분석이 끝나면 영상 파일은 지우고 2초 칸 기록만 저장합니다.</td></tr>
<tr><td>아픈 것도 알 수 있나요?</td><td>진단하지 않습니다. 평소와 다른 행동 변화를 알려 보호자가 확인하게 합니다.</td></tr>
<tr><td>배포되어 있나요?</td><td>화면은 Vercel(honjaitgae.vercel.app)에 배포했습니다. 분석 서버는 모델과 기록 저장소 때문에 이 PC에서 돌리고 ngrok 고정 주소로 연결합니다. 서버를 클라우드로 옮기는 것이 다음 단계입니다.</td></tr>
</table>
"""


def render(html, out):
    browser = next((b for b in BROWSERS if Path(b).exists()), None)
    if browser is None:
        sys.exit("Chrome 또는 Edge를 찾지 못했습니다.")
    page = out.with_suffix(".html")
    page.write_text(html, encoding="utf-8")
    subprocess.run([browser, "--headless", "--disable-gpu", "--no-pdf-header-footer", "--allow-file-access-from-files",
                    "--virtual-time-budget=15000", f"--print-to-pdf={out}", page.as_uri()], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(out)


def main():
    if LONG_ELAPSED is None:
        sys.exit("LONG_ELAPSED(10분 영상 분석 실측 초)를 먼저 채우세요.")
    OUT.mkdir(parents=True, exist_ok=True)
    head = f'<!doctype html><html lang="ko"><head><meta charset="utf-8">{FONTS}<style>'
    render(head + CSS + "</style></head><body>" + "".join(slides()) + "</body></html>", OUT / "honjaitgae_slides.pdf")
    render(head + SCRIPT_CSS + "</style></head><body>" + script() + "</body></html>", OUT / "honjaitgae_script.pdf")


if __name__ == "__main__":
    main()
