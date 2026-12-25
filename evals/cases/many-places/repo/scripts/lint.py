import re
import sys
from pathlib import Path

bad = 0
for path in sorted(Path("club").rglob("*.py")):
    for number, line in enumerate(path.read_text().splitlines(), 1):
        if re.search(r"\bprint\(|\.today\(|\.now\(|time\.time\(", line) or len(line) > 120:
            bad += 1
            print(f"{path}:{number}: not allowed: {line.strip()}", file=sys.stderr)
sys.exit(1 if bad else 0)
