#!/usr/bin/env bash
# GPU 서버에서 Validation 최종 평가를 조각으로 나눠 동시에 돌리고, 다 끝나면 합친 뒤 업로드한 이미지를 지운다.
# 실행(서버): setsid nohup bash scripts/run_validation_gpu.sh > outputs/validation_run.log 2>&1 &
# 중간에 멈췄으면 같은 명령으로 다시 실행한다. 끝난 조각은 건너뛴다.
set -u
cd "$(dirname "$0")/.."
PY=~/work/honjaitgae/.venv/bin/python
DATA=~/work/honjaitgae/data/val_eval
JOBS=${JOBS:-24}       # 동시에 돌릴 작업 수
PER=${PER:-180}        # 조각 하나가 맡을 영상 수

# 클래스마다 영상 수에 맞춰 조각 수를 정한다
$PY - "$PER" > outputs/validation_jobs.txt <<'EOF'
import math, sys
import pandas as pd
per = int(sys.argv[1])
s = pd.read_csv("data/splits/test.csv")
for c, n in s.groupby("cls").size().items():
    k = math.ceil(n / per)
    for i in range(k):
        print(c, i, k)
EOF
echo "시작 $(date) 조각 $(wc -l < outputs/validation_jobs.txt)개, 동시 ${JOBS}개"

xargs -P "$JOBS" -L 1 sh -c "$PY scripts/eval_validation_gpu.py --data $DATA --cls \$0 --shard \$1 --shards \$2 >> outputs/validation_part.log 2>&1" \
  < outputs/validation_jobs.txt

echo "조각 끝 $(date)"
if $PY scripts/eval_validation_gpu.py --merge; then
  # 평가가 모두 끝났을 때만 서버에 올린 AI Hub 이미지를 지운다
  rm -r -- "$DATA" ~/work/honjaitgae/data/val_eval_check
  echo "합치기 완료, 업로드 이미지 삭제 $(date)"
else
  echo "합치기 실패: 빠진 조각이 있습니다. 같은 명령으로 다시 실행하세요. $(date)"
fi
