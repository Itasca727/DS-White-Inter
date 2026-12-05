"""Reuse all Min V3 changes exactly as published, before applying the Inter overlay."""
import sys, subprocess, tempfile, textwrap
from pathlib import Path
workflow=Path(sys.argv[1]).read_text(encoding='utf-8')
start="          cat > /tmp/white-patch.py <<'PY_PATCH'\n"
end='          PY_PATCH\n'
assert workflow.count(start)==1 and workflow.count(end)==1, 'Unexpected pinned Min workflow'
script=textwrap.dedent(workflow.split(start,1)[1].split(end,1)[0])
with tempfile.TemporaryDirectory() as temp:
    path=Path(temp)/'min.py';path.write_text(script,encoding='utf-8')
    subprocess.run([sys.executable,str(path),sys.argv[2]],check=True)
