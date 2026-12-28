"""펫캠 각도 반려견 사진에서 두 검출기의 박스를 저장하고 확인용 모음 이미지를 만든다(CPU).

대상: data/petcam_dog/ (사용자가 모은 내부 평가용 사진, 정답 박스 없음).
설정: service = YOLO11n ONNX 320, 동물 7종, 0.25 / yolox = YOLOX-Nano ONNX 416, dog만, 0.10. 둘 다 박스 하나.
채점: 박스가 실제 개를 가리킬 때만 성공. 사람이 모음 이미지를 보고 판정해 outputs/detectors/petcam/judge.json에 적는다.

사용(저장소 루트, .venv): python scripts/eval_petcam.py <모음 이미지 저장 폴더>
결과: outputs/detectors/petcam/boxes.json
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT)]
from eval_detector_behavior import make_detector  # noqa: E402
from eval_negatives import service_detector  # noqa: E402

OUT = ROOT / "outputs" / "detectors" / "petcam"


def main():
    files = sorted((ROOT / "data" / "petcam_dog").iterdir())
    svc, yx = service_detector(), make_detector("yolox")
    rows = []
    for p in files:
        frame = np.asarray(Image.open(p).convert("RGB"))[:, :, ::-1].copy()  # BGR
        b = yx(frame)
        rows.append({"file": p.name, "service": svc(frame), "yolox": None if b is None else {"box": list(b)}})
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "boxes.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")

    # 확인용: 왼쪽 서비스(하늘색), 오른쪽 YOLOX(빨간색)
    sheet_dir = Path(sys.argv[1])
    for start in range(0, len(rows), 8):
        part = rows[start:start + 8]
        sheet = Image.new("RGB", (2 * 740, len(part) * 380), "white")
        d = ImageDraw.Draw(sheet)
        for i, r in enumerate(part):
            for j, (k, color) in enumerate((("service", "cyan"), ("yolox", "red"))):
                im = Image.open(ROOT / "data" / "petcam_dog" / r["file"]).convert("RGB")
                if r[k]:
                    x, y, w, h = r[k]["box"]
                    ImageDraw.Draw(im).rectangle((x, y, x + w, y + h), outline=color, width=max(3, im.width // 120))
                im.thumbnail((730, 350))
                sheet.paste(im, (j * 740 + 5, i * 380 + 2))
                lab = f"{start + i + 1}. {r['file'][:40]}  {k}: " + ((r[k].get("cls", "dog") if r[k] else "none"))
                d.rectangle((j * 740, i * 380 + 355, j * 740 + 740, i * 380 + 378), fill="black")
                d.text((j * 740 + 5, i * 380 + 360), lab, fill="yellow")
        sheet.save(sheet_dir / f"petcam_{start // 8}.jpg", quality=85)


if __name__ == "__main__":
    main()
