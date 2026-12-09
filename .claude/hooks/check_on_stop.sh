#!/usr/bin/env bash
# Stop 훅: pc/·tracker/·scripts/ 파일이 마지막 통과 이후 바뀌었으면 scripts/check.sh를 돌린다.
# 실패하면 exit 2로 출력을 Claude에게 돌려줘서 고치게 한다.
cd "$(dirname "$0")/../.."
input=$(cat)
# 이미 이 훅 때문에 계속하는 중이면 다시 막지 않는다 (무한 반복 방지)
grep -q '"stop_hook_active": *true' <<<"$input" && exit 0

stamp=.git/claude-check-stamp
if [[ -f $stamp ]]; then
    changed=$(find pc tracker scripts -newer "$stamp" -type f \( -name '*.py' -o -name '*.sh' \) \
        -not -path '*/__pycache__/*' 2>/dev/null | head -1)
    [[ -z $changed ]] && exit 0
fi

if out=$(scripts/check.sh 2>&1); then
    touch "$stamp"
    exit 0
fi
{ echo "scripts/check.sh 실패. 고친 뒤 끝내거나, 고칠 수 없으면 실패를 그대로 보고하세요."; tail -40 <<<"$out"; } >&2
exit 2
