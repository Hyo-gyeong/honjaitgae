"""라벨 JSON의 metadata 집계 (압축 해제 없이 읽기 전용).

확인 항목:
  1. 개체 식별 가능성: (견종, 성별, 나이, 중성화) 조합 / 촬영일 단위 그룹 크기
  2. 영상에 반려견이 1마리인지 (owner.animalCount)
  3. 촬영 환경: 장소, 해상도, 길이
  4. 라벨 일관성: zip 클래스명 vs metadata.action, metadata.action vs inspect.action

사용: python -I scripts/inspect_metadata.py "<DOG 폴더 경로>"
"""
import collections
import json
import os
import statistics
import sys
import zipfile


def main(base):
    labels = {f[4:-4]: f for f in os.listdir(base) if f.startswith("[라벨]")}
    rows = []
    for cls, fn in sorted(labels.items()):
        with zipfile.ZipFile(os.path.join(base, fn)) as z:
            for info in z.infolist():
                if not info.filename.lower().endswith(".json"):
                    continue
                d = json.loads(z.read(info).decode("utf-8"))
                m = d["metadata"]
                a = m["animal"]
                rows.append({
                    "cls": cls,
                    "date": d["file_video"].split("/")[0],
                    "dog": (a.get("breed"), a.get("gender"), a.get("age"), a.get("neuter")),
                    "count": m["owner"].get("animalCount"),
                    "loc": m.get("location"),
                    "size": (m.get("width"), m.get("height")),
                    "dur": m.get("duration"),
                    "act": m["action"].strip(),
                    "insp": m["inspect"]["action"].strip(),
                })
    n = len(rows)
    print("영상 수:", n)

    # 1. 개체 식별 가능성
    dogs = collections.Counter(r["dog"] for r in rows)
    dog_dates = collections.Counter((r["date"], r["dog"]) for r in rows)
    print("\n[1] (견종,성별,나이,중성화) 조합 수:", len(dogs))
    print("    조합당 영상 수 중앙값/최대:", statistics.median(dogs.values()), max(dogs.values()))
    print("    상위 5개 조합:", dogs.most_common(5))
    print("    (촬영일, 조합) 그룹 수:", len(dog_dates),
          "| 그룹당 영상 수 중앙값/최대:", statistics.median(dog_dates.values()), max(dog_dates.values()))
    dates = collections.Counter(r["date"] for r in rows)
    print("    촬영일 수:", len(dates), "| 일자당 영상 수 중앙값/최대:",
          statistics.median(dates.values()), max(dates.values()))
    cls_per_dog = collections.defaultdict(set)
    for r in rows:
        cls_per_dog[r["dog"]].add(r["cls"])
    multi = sum(1 for s in cls_per_dog.values() if len(s) > 1)
    print("    2개 이상 클래스에 나타나는 조합 수:", multi, "/", len(cls_per_dog))
    breeds = collections.Counter(r["dog"][0] for r in rows)
    print("    견종 수:", len(breeds), "| 상위 5:", breeds.most_common(5))

    # 2. 반려견 수
    print("\n[2] owner.animalCount 분포:", dict(collections.Counter(r["count"] for r in rows)))

    # 3. 촬영 환경
    print("\n[3] 장소:", dict(collections.Counter(r["loc"] for r in rows)))
    print("    해상도(가로,세로) 상위:", collections.Counter(r["size"] for r in rows).most_common(4))
    durs = [r["dur"] for r in rows if r["dur"]]
    print(f"    길이(초): 최소 {min(durs):.1f} / 중앙값 {statistics.median(durs):.1f} / 최대 {max(durs):.1f}")

    # 4. 라벨 일관성
    same = sum(1 for r in rows if r["act"] == r["insp"])
    print(f"\n[4] metadata.action == inspect.action: {same}/{n}")
    by_cls = collections.defaultdict(collections.Counter)
    for r in rows:
        by_cls[r["cls"]][r["act"]] += 1
    cross = collections.defaultdict(set)
    for c, cnt in by_cls.items():
        for act in cnt:
            cross[act].add(c)
    shared = {a: sorted(cs) for a, cs in cross.items() if len(cs) > 1}
    print("    서로 다른 클래스 zip에 동시에 나타나는 action 문자열:", shared or "없음")
    diff = [(r["cls"], r["act"], r["insp"]) for r in rows if r["act"] != r["insp"]]
    print("    action != inspect.action 예시:", diff[:5])


if __name__ == "__main__":
    main(sys.argv[1])
