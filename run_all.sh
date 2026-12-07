#!/bin/bash
# Run the full pipeline in order.
# Optional: export BLS_API_KEY=your_key  (v2: 50 series/req, 500 req/day)
# Without a key it falls back to v1 (25 series/req, 25 req/day).

set -e

echo "=== Pull JOLTS data from BLS ==="
python3 pull.py

echo ""
echo "=== Load into SQLite ==="
python3 load.py

echo ""
echo "=== Validate ==="
python3 validate.py

echo ""
echo "=== Build clean tables and metrics ==="
python3 metrics.py

echo ""
echo "=== Verify against BLS ==="
python3 verify.py

echo ""
echo "=== Analyze and write FINDINGS.md ==="
python3 analyze.py

echo ""
echo "Pipeline complete."
echo "Outputs: jolts.db, raw/, charts/, FINDINGS.md, VERIFICATION.md"
