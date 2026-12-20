#!/data/data/com.termux/files/usr/bin/sh
# One-command daily monitoring: paper runner + digest. Run once per day.
cd ~/memecoin-desk || exit 1
mkdir -p monitoring
export V4_PAPER_EXEC=true
python -m execution.paper_runner >> monitoring/runner.log 2>&1
python -m learning.digest >> monitoring/digest.log 2>&1
echo "monitoring done $(date)"
