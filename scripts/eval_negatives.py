"""개 없는 이미지에서 검출기 오검출을 센다(CPU, 내부 초기 점검).

대상: data/negatives/<유형>/ (empty_room, cat, plush, person). 실제 개가 보이는 파일은 EXCLUDE로 뺀다.
설정: service = YOLO11n ONNX 320, 동물 7종 인정, 점수 0.25 / yolox = YOLOX-Nano ONNX 416, dog만, 점수 0.10.
오검출: 이미지에서 '반려견 박스'가 하나라도 나오면 1장. service는 이긴 클래스가 dog인지, 다른 허용 동물인지 나눠 기록한다.

v2: empty_room·cat·plush는 data/negatives_v2/, person은 data/negatives/의 23장을 쓴다.

사용(저장소 루트, .venv): python scripts/eval_negatives.py [--set v1|v2]
결과: outputs/detectors/negatives/results.json (v1), results_v2.json (v2)
"""
import argparse
import ast
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT)]
from backend.app import config, detector  # noqa: E402
from eval_detector_behavior import make_detector, ort_session  # noqa: E402

# 2026-12-23 이전 서비스 설정(동물 7종, 0.25). 서비스 코드는 dog만·0.10으로 바뀌었으므로 비교 재현용으로 따로 둔다
OLD_ANIMALS, OLD_SCORE = ["dog", "cat", "teddy bear", "sheep", "bear", "horse", "cow"], 0.25
TYPES = ["empty_room", "cat", "plush", "person"]
EXCLUDE = {"person/imgi_150_images.jpg", "person/imgi_172_Jeffers-Grove-0578.jpg"}  # 실제 개가 찍힘
EXCLUDE_V2 = {
    "empty_room/imgi_212_images.jpg", "plush/imgi_136_v1-328589737140288.jpg",  # 실제 개가 찍힘
    "empty_room/imgi_375_image.jpg", "plush/imgi_342_images.jpg",  # 개인지 불분명
    "empty_room/imgi_62_images.jpg", "empty_room/imgi_249_jy5lnyh6urm0hgepn950.jpg",  # 고양이가 있어 빈 실내가 아님
}  # 3D 렌더링 개(imgi_388)는 아래에서 접두어로 뺀다
OUT = ROOT / "outputs" / "detectors" / "negatives"


def service_detector():
    """서비스 방식 그대로 + 이긴 클래스 이름도 돌려준다."""
    sess = ort_session(config.DETECTOR_WEIGHTS)
    names = ast.literal_eval(sess.get_modelmeta().custom_metadata_map["names"])
    ids = np.array([k for k, v in names.items() if v in OLD_ANIMALS])

    def run(frame):
        x, r, left, top = detector._letterbox(frame)
        out = sess.run(None, {"images": x})[0][0]
        sc = out[4:][ids]
        s = sc.max(0)
        i = int(s.argmax())
        if s[i] < OLD_SCORE:
            return None
        cx, cy, bw, bh = out[:4, i]
        box = [float((cx - bw / 2 - left) / r), float((cy - bh / 2 - top) / r), float(bw / r), float(bh / r)]
        return {"cls": names[int(ids[sc[:, i].argmax()])], "score": float(s[i]), "box": box}
    return run


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--set", choices=["v1", "v2"], default="v1")
    v2 = a.parse_args().set == "v2"
    old, new = ROOT / "data" / "negatives", ROOT / "data" / "negatives_v2"
    files = []
    for t in TYPES:
        base = new if v2 and t != "person" else old
        skip = EXCLUDE | EXCLUDE_V2 if v2 else EXCLUDE
        files += [p for p in sorted((base / t).iterdir()) if f"{t}/{p.name}" not in skip
                  and not (v2 and t == "empty_room" and p.name.startswith("imgi_388_"))]
    svc, yx = service_detector(), make_detector("yolox")
    rows = []
    for p in files:
        frame = np.asarray(Image.open(p).convert("RGB"))[:, :, ::-1].copy()  # BGR
        b = yx(frame)
        rows.append({"file": p.relative_to(p.parents[1]).as_posix(), "root": p.parents[1].name, "type": p.parent.name,
                     "service": svc(frame), "yolox": None if b is None else {"box": list(b)}})
    summary = {}
    for t in TYPES:
        R = [r for r in rows if r["type"] == t]
        s = [r["service"] for r in R if r["service"]]
        summary[t] = {"n": len(R), "service_fp": len(s),
                      "service_as_dog": sum(x["cls"] == "dog" for x in s),
                      "service_other_animal": {c: sum(x["cls"] == c for x in s) for c in sorted({x["cls"] for x in s} - {"dog"})},
                      "yolox_fp": sum(r["yolox"] is not None for r in R)}
        print(t, summary[t])
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / ("results_v2.json" if v2 else "results.json")).write_text(json.dumps({"excluded": sorted(skip), "summary": summary, "rows": rows},
                                                 ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
