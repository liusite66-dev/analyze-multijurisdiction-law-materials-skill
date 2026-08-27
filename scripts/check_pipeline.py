#!/usr/bin/env python3
import ast,sys
from pathlib import Path
def main():
 root=Path(sys.argv[1] if len(sys.argv)>1 else Path(__file__).resolve().parents[1])
 required=['SKILL.md','AGENTS.md','scripts/run_pipeline.py','references/analysis-schema.md','agents/openai.yaml']
 missing=[x for x in required if not (root/x).is_file()]
 if missing: print('Missing: '+', '.join(missing),file=sys.stderr); return 2
 for path in (root/'scripts').glob('*.py'): ast.parse(path.read_text(encoding='utf-8'))
 if 'TODO' in (root/'SKILL.md').read_text(encoding='utf-8'): print('TODO remains',file=sys.stderr); return 2
 print('PIPELINE OK'); return 0
if __name__=='__main__': raise SystemExit(main())
