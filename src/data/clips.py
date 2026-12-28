"""5fps 연속 8장 클립 만들기와 빠진 박스 보간. 평가와 서비스 후보가 같은 규칙을 쓴다.

규칙
- 인접 프레임 간격이 150~260ms(5fps 한 칸)인 구간만 잇는다. 프레임이 없거나 끊긴 곳은 잇지 않는다.
- 구간 안에서 8장 창을 4장 간격으로 자른다.
- 창 안에서 박스가 빠진 프레임이 0장이면 그대로 쓴다.
- 1장이고 창의 양 끝이 아니며, 앞뒤 박스의 IoU가 0.3 이상(같은 개로 봄)이면 앞뒤 박스의 평균으로 채운다.
- 그 밖의 창은 버린다.
"""
LEN, STRIDE = 8, 4
GAP = (150, 260)   # ms
MIN_IOU = 0.3
MIN_DET = 4        # 통합 크롭(⑤): 8장 중 반려견이 검출된 장이 이만큼 있어야 창을 쓴다


def iou(a, b):
    """(x, y, w, h) 두 박스의 IoU."""
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[0] + a[2], b[0] + b[2]), min(a[1] + a[3], b[1] + b[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    union = a[2] * a[3] + b[2] * b[3] - inter
    return inter / union if union > 0 else 0.0


def runs(frames, ts):
    """타임스탬프가 5fps 간격으로 이어지는 구간들(프레임 번호 리스트)."""
    nums = sorted(frames)
    out, cur = [], nums[:1]
    for a, b in zip(nums, nums[1:]):
        if GAP[0] <= ts[b] - ts[a] <= GAP[1]:
            cur.append(b)
        else:
            out.append(cur)
            cur = [b]
    if cur:
        out.append(cur)
    return out


def make_clips(boxes, ts):
    """boxes: {프레임 번호: (x, y, w, h) 또는 None}, ts: {프레임 번호: ms}.

    반환: [[(프레임 번호, 박스), ... 8개], ...]. 보간한 박스도 박스 자리에 들어간다.
    """
    clips = []
    for run in runs(boxes, ts):
        for s in range(0, len(run) - LEN + 1, STRIDE):
            nums = run[s:s + LEN]
            bs = [boxes[n] for n in nums]
            miss = [i for i, b in enumerate(bs) if b is None]
            if len(miss) > 1:
                continue
            if miss:
                i = miss[0]
                if i in (0, LEN - 1) or iou(bs[i - 1], bs[i + 1]) < MIN_IOU:
                    continue
                bs[i] = tuple((p + q) / 2 for p, q in zip(bs[i - 1], bs[i + 1]))
            clips.append(list(zip(nums, bs)))
    return clips


def pick_windows(items):
    """통합 크롭(⑤) 창 고르기. 평가와 서비스가 같이 쓴다.

    items: 시간 순서의 (번호, ms, 박스 또는 None, 덧붙일 값). 전체를 메모리에 두지 않고 하나씩 읽는다.
    - 간격이 150~260ms가 아니면 연속 구간을 끊는다.
    - 구간 안에서 4장 간격으로 8장 창을 만들고, 구간 마지막 8장이 아직 없으면 하나 더 만든다(중복 없음).
    - 8장 중 박스가 있는 장이 MIN_DET 미만인 창은 버린다.
    창이 완성되는 대로 items 8개짜리 리스트를 돌려준다.
    """
    from collections import deque
    buf, n, prev = deque(maxlen=LEN), 0, None

    def ok():
        return sum(it[2] is not None for it in buf) >= MIN_DET

    for it in items:
        if prev is not None and not GAP[0] <= it[1] - prev <= GAP[1]:
            if n >= LEN and (n - LEN) % STRIDE and ok():   # 끝난 구간의 마지막 8장
                yield list(buf)
            buf.clear()
            n = 0
        buf.append(it)
        n, prev = n + 1, it[1]
        if n >= LEN and (n - LEN) % STRIDE == 0 and ok():  # 시작이 0, 4, 8…인 창
            yield list(buf)
    if n >= LEN and (n - LEN) % STRIDE and ok():
        yield list(buf)
