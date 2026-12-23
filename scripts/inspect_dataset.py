"""AI Hub 반려견 행동 Validation zip 검증 (압축 해제 없이 읽기 전용).

확인 항목:
  1. 클래스별 [라벨]/[원천] zip 존재 여부
  2. 영상 수, JSON 프레임 수, 이미지 수
  3. JSON frame_number <-> 이미지 파일명 전수 일치
  4. bounding_box 누락, metadata.action 표기 종류

사용: python -I scripts/inspect_dataset.py "<DOG 폴더 경로>"
"""
import collections
import json
import os
import re
import sys
import zipfile

# 이미지 파일명: <클래스>/<날짜_이름.mp4>/frame_<번호>_timestamp_<ms>.jpg
IMG_RE = re.compile(r"^(?P<cls>[^/]+)/(?P<video>[^/]+)/frame_(?P<n>\d+)_timestamp_\d+\.jpg$", re.I)


def main(base):
    files = sorted(os.listdir(base))
    labels = {f[4:-4]: f for f in files if f.startswith("[라벨]")}
    sources = {f[4:-4]: f for f in files if f.startswith("[원천]")}
    print(f"클래스 수: 라벨 {len(labels)}, 원천 {len(sources)}")
    for c in sorted(set(labels) ^ set(sources)):
        print(f"[경고] 한쪽 zip만 존재: {c}")

    total = collections.Counter()
    for c in sorted(set(labels) & set(sources)):
        # JSON에서 (영상, 프레임번호) 집합 수집
        json_frames, no_bbox, actions = set(), 0, collections.Counter()
        with zipfile.ZipFile(os.path.join(base, labels[c])) as z:
            for info in z.infolist():
                if not info.filename.lower().endswith(".json"):
                    continue
                d = json.loads(z.read(info).decode("utf-8"))
                video = os.path.basename(info.filename)[:-5]  # 끝의 ".json" 제거 -> *.mp4
                actions[d["metadata"]["action"].strip()] += 1
                for a in d["annotations"]:
                    json_frames.add((video, a["frame_number"]))
                    if not a.get("bounding_box"):
                        no_bbox += 1
        # 이미지에서 (영상, 프레임번호) 집합 수집
        img_frames, bad_name = set(), 0
        with zipfile.ZipFile(os.path.join(base, sources[c])) as z:
            for info in z.infolist():
                if info.is_dir():
                    continue
                m = IMG_RE.match(info.filename)
                if not m:
                    bad_name += 1
                    continue
                img_frames.add((m["video"], int(m["n"])))
        only_json = len(json_frames - img_frames)
        only_img = len(img_frames - json_frames)
        print(f"{c:12s} 영상 {len({v for v, _ in json_frames}):4d} | JSON프레임 {len(json_frames):6d} | "
              f"이미지 {len(img_frames):6d} | JSON만 {only_json} | 이미지만 {only_img} | "
              f"bbox없음 {no_bbox} | 이름이상 {bad_name} | action표기 {len(actions)}종")
        total["videos"] += len({v for v, _ in json_frames})
        total["json_frames"] += len(json_frames)
        total["images"] += len(img_frames)
        total["mismatch"] += only_json + only_img
    print("합계:", dict(total))


if __name__ == "__main__":
    main(sys.argv[1])
