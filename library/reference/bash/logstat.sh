#!/usr/bin/env bash
set -euo pipefail
usage() { echo "usage: logstat.sh [-n N] [--since YYYY-MM-DD] [FILE...]" >&2; exit 2; }
n=5 since=""
files=()
while [ $# -gt 0 ]; do
  case $1 in
    -n) [ $# -ge 2 ] || usage; [[ $2 =~ ^[0-9]+$ ]] || usage; n=$2; shift 2 ;;
    --since) [ $# -ge 2 ] || usage; [[ $2 =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]] || usage
             date -d "$2" >/dev/null 2>&1 || usage; since=${2//-/}; shift 2 ;;
    --) shift; files+=("$@"); break ;;
    -?*) usage ;;
    *) files+=("$1"); shift ;;
  esac
done
for f in "${files[@]+"${files[@]}"}"; do
  [ -f "$f" ] || { echo "logstat.sh: $f: no such file" >&2; exit 1; }
done
emit() {
  if [ ${#files[@]} -eq 0 ]; then cat; return; fi
  for f in "${files[@]}"; do
    case $f in *.gz) zcat -- "$f" ;; *) cat -- "$f" ;; esac
  done
}
emit | LC_ALL=C awk -v n="$n" -v since="$since" '
BEGIN { split("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec", m, " "); for (i = 1; i <= 12; i++) mon[m[i]] = sprintf("%02d", i) }
{
  if ($0 !~ /^[0-9.:a-fA-F]+ [^ ]+ [^ ]+ \[[0-9][0-9]\/[A-Z][a-z][a-z]\/[0-9][0-9][0-9][0-9]:[0-9][0-9]:[0-9][0-9]:[0-9][0-9] [+-][0-9][0-9][0-9][0-9]\] "[A-Z]+ [^ "]+ [^ "]+" [0-9][0-9][0-9] ([0-9]+|-)$/) { bad++; next }
  split(substr($4, 2), t, /[\/:]/)
  if (!(t[2] in mon)) { bad++; next }
  d = t[3] mon[t[2]] t[1]
  if (since != "" && d < since) next
  req++; ips[$1] = 1
  c = substr($9, 1, 1); st[c]++
  p = $7; sub(/\?.*/, "", p); paths[p]++
}
END {
  u = 0; for (i in ips) u++
  printf "requests %d\nunique_ips %d\nstatus_2xx %d\nstatus_3xx %d\nstatus_4xx %d\nstatus_5xx %d\nmalformed %d\ntop_paths\n", req, u, st[2], st[3], st[4], st[5], bad
  for (p in paths) print paths[p] "\t" p | "sort -t \"\t\" -k1,1nr -k2,2 | head -n " n " | tr \"\t\" \" \""
}'
