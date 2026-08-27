#!/usr/bin/env python3
from __future__ import annotations
import argparse, hashlib, json, os, re, shutil, subprocess, sys, zipfile
from datetime import datetime
from pathlib import Path
from docx import Document
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

SUPPORTED={'.docx','.doc','.pdf','.txt','.md','.html','.htm','.xlsx','.xls','.pptx','.ppt','.png','.jpg','.jpeg','.tif','.tiff','.bmp'}; ARCHIVE={'.zip'}; FORBIDDEN={'.exe','.dll','.dylib','.sh','.bat','.cmd','.js','.jar','.py'}
MARKER='.comparative-law-workspace'; SCHEMA='multijurisdiction-law-materials/v1'; MAX_FILES=2000; MAX_FILE=100*1024*1024; MAX_TOTAL=1024*1024*1024; MAX_RATIO=100
SECTIONS=['scope','application','definitions','purpose','requirements','obligations','exceptions','procedure','remedies','penalties','effective','entry into force','适用范围','定义','目的','要件','义务','例外','程序','救济','责任','罚则','生效']
class PipelineError(RuntimeError): pass
def digest(path):
 h=hashlib.sha256()
 with Path(path).open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
 return h.hexdigest()
def reliable(v): return len(re.sub(r'\s+','',v or ''))>=20 and '�' not in (v or '')
def safe_workspace(v):
 p=Path(v).resolve()
 if p.exists() and any(p.iterdir()): raise PipelineError('工作目录必须不存在或为空')
 p.mkdir(parents=True,mode=0o700); os.chmod(p,0o700); (p/MARKER).write_text('temporary\n'); return p
def cleanup(v):
 p=Path(v).resolve()
 if not (p/MARKER).is_file() or p in {Path('/').resolve(),Path.home().resolve()} or len(p.parts)<4: raise PipelineError('拒绝清理未标记或过于宽泛的目录')
 shutil.rmtree(p)
def venv_python():
 root=Path(os.environ.get('CODEX_SKILL_RUNTIME_DIR',Path.home()/'.cache'/'codex-skills'/'comparative-law')).expanduser()
 return root/'venv'/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
def ensure_markitdown():
 py=venv_python(); available=str(py) if py.exists() else sys.executable
 if subprocess.run([available,'-c','import markitdown'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0: return available,'already_available'
 py.parent.parent.mkdir(parents=True,exist_ok=True)
 if not py.exists():
  r=subprocess.run([sys.executable,'-m','venv',str(py.parent.parent)],text=True,capture_output=True,timeout=180)
  if r.returncode: raise PipelineError('无法创建MarkItDown受控虚拟环境')
 r=subprocess.run([str(py),'-m','pip','install','--disable-pip-version-check','markitdown'],text=True,capture_output=True,timeout=300)
 if r.returncode: raise PipelineError('自动安装MarkItDown失败；请检查本机网络或配置离线依赖包后重试')
 return str(py),'installed_managed_venv'
def safe_extract(archive,dest):
 total=0; output=[]
 with zipfile.ZipFile(archive) as z:
  if len(z.infolist())>MAX_FILES: raise PipelineError('ZIP文件数量超过安全上限')
  for info in z.infolist():
   rel=Path(info.filename)
   if info.is_dir(): continue
   if rel.is_absolute() or '..' in rel.parts: raise PipelineError('ZIP包含路径穿越条目')
   if rel.suffix.lower() in ARCHIVE: raise PipelineError('不支持嵌套压缩包')
   if rel.suffix.lower() in FORBIDDEN: raise PipelineError('ZIP包含可执行或脚本文件')
   if info.file_size>MAX_FILE or (info.compress_size and info.file_size/info.compress_size>MAX_RATIO): raise PipelineError('ZIP包含超大文件或异常压缩比')
   total+=info.file_size
   if total>MAX_TOTAL: raise PipelineError('ZIP解压总量超过安全上限')
   target=(dest/rel).resolve()
   if dest.resolve() not in target.parents: raise PipelineError('ZIP目标路径越界')
   target.parent.mkdir(parents=True,exist_ok=True)
   with z.open(info) as src,target.open('wb') as out: shutil.copyfileobj(src,out)
   output.append(target)
 return output
def collect(inputs,workspace):
 files=[]; unpack=workspace/'unpacked'; unpack.mkdir()
 for raw in inputs:
  p=Path(raw).expanduser().resolve()
  if not p.exists(): raise PipelineError(f'输入不存在：{p}')
  candidates=sorted(x for x in p.rglob('*') if x.is_file()) if p.is_dir() else [p]
  for item in candidates:
   if item.suffix.lower() in ARCHIVE: files.extend(safe_extract(item,unpack/f'{len(files):04d}'))
   elif item.suffix.lower() in SUPPORTED: files.append(item)
   elif item.suffix.lower() in FORBIDDEN: raise PipelineError(f'拒绝可执行或脚本文件：{item.name}')
 if not files: raise PipelineError('没有发现支持的比较法材料')
 if len(files)>MAX_FILES: raise PipelineError('材料数量超过安全上限')
 return files
def markitdown(py,path):
 if path.suffix.lower() in {'.txt','.md'}: return path.read_text(encoding='utf-8',errors='replace'),'plain_text'
 code='from markitdown import MarkItDown; import sys; r=MarkItDown().convert_local(sys.argv[1]); print(getattr(r,"markdown","") or getattr(r,"text_content","") or "")'
 r=subprocess.run([py,'-c',code,str(path)],text=True,capture_output=True,timeout=300)
 return (r.stdout,'MarkItDown convert_local') if r.returncode==0 else ('','MarkItDown转换失败')
def ocr(path):
 try:
  r=subprocess.run(['tesseract',str(path),'stdout','-l','eng+chi_sim'],text=True,capture_output=True,timeout=300)
  if r.returncode==0 and reliable(r.stdout): return r.stdout,'本地Tesseract OCR（待复核）'
 except (FileNotFoundError,subprocess.SubprocessError): pass
 return '','本地OCR不可用或无可靠结果'
def convert(py,path):
 text,note=markitdown(py,path)
 if not reliable(text) and path.suffix.lower() in {'.png','.jpg','.jpeg','.tif','.tiff','.bmp'}: text,note=ocr(path)
 return (text,note) if reliable(text) else ('',note or '无法取得可靠文本')
def split_chunks(text,source_id):
 starts=[]; low=text.lower()
 for s in SECTIONS:
  for m in re.finditer(re.escape(s.lower()),low): starts.append((m.start(),s))
 starts=sorted(set(starts)); result=[]
 if not starts:
  for start in range(0,len(text),6000): result.append({'chunk_id':f'{source_id}-C{len(result)+1:03d}','section':'连续文本','start':start,'end':min(start+6000,len(text))})
 else:
  if starts[0][0]>0: starts.insert(0,(0,'文首'))
  for i,(start,section) in enumerate(starts): result.append({'chunk_id':f'{source_id}-C{i+1:03d}','section':section,'start':start,'end':starts[i+1][0] if i+1<len(starts) else len(text)})
 return result
def load_json(path,label):
 try: return json.loads(Path(path).read_text(encoding='utf-8'))
 except Exception as exc: raise PipelineError(f'{label}不是有效JSON：{exc}') from exc
def prepare(args):
 if args.processing_environment=='cloud' and not args.privacy_confirmed: raise PipelineError('云端环境必须先取得用户明确知情确认')
 query=load_json(args.query_json,'query-json'); declarations=load_json(args.materials_json,'materials-json')
 if not isinstance(query,dict) or not all(str(query.get(x,'')).strip() for x in ('title','legal_issue')) or not isinstance(query.get('jurisdictions'),list) or not query['jurisdictions']: raise PipelineError('query-json必须包含title、legal_issue和非空jurisdictions')
 if not isinstance(declarations,list) or not declarations: raise PipelineError('materials-json必须为非空数组')
 declared={str(x.get('file')):x for x in declarations if isinstance(x,dict) and x.get('file')}
 workspace=safe_workspace(args.workspace)
 try:
  md_dir=workspace/'markdown'; chunks_dir=workspace/'chunks'; md_dir.mkdir(); chunks_dir.mkdir(); files=collect(args.input,workspace)
  if any(path.suffix.lower() not in {'.txt','.md'} for path in files): py,dependency_status=ensure_markitdown()
  else: py,dependency_status=sys.executable,'not_required_plain_text'
  records=[]; seen={}
  for i,path in enumerate(files,1):
   declaration=declared.get(path.name)
   if not declaration: raise PipelineError(f'materials-json缺少文件声明：{path.name}')
   if any(not str(declaration.get(k,'')).strip() for k in ('jurisdiction','material_type','language')): raise PipelineError(f'{path.name}声明缺少jurisdiction、material_type或language')
   source_id=str(declaration.get('source_id') or f'SRC-{i:05d}'); source_hash=digest(path); duplicate=seen.get(source_hash); seen.setdefault(source_hash,source_id); text,note=convert(py,path); status='重复' if duplicate else ('成功' if text else '无法读取')
   record={'source_id':source_id,'source_name':path.name,'source_path':str(path),'source_sha256':source_hash,'format':path.suffix.lower(),'status':status,'duplicate_of':duplicate or '','conversion':note,'char_count':len(text),'ocr_review_required':'OCR' in note,'declaration':declaration,'markdown_path':'','chunks_path':''}
   if text:
    header=f'# {path.name}\n\n- 材料ID：{source_id}\n- 法域：{declaration["jurisdiction"]}\n- SHA-256：{source_hash}\n- 转换：{note}\n\n'; md=md_dir/f'{source_id}.md'; md.write_text(header+text,encoding='utf-8'); os.chmod(md,0o600); ch=chunks_dir/f'{source_id}.json'; ch.write_text(json.dumps(split_chunks(text,source_id),ensure_ascii=False,indent=2),encoding='utf-8'); os.chmod(ch,0o600); record.update({'markdown_path':str(md),'chunks_path':str(ch)})
   records.append(record)
  index={'schema':SCHEMA,'query':query,'dependency_status':dependency_status,'sources':records,'reading_policy':'先读索引，后按法域与功能维度读取切片；不得默认加载全部Markdown'}; index_path=workspace/'comparative-index.json'; index_path.write_text(json.dumps(index,ensure_ascii=False,indent=2),encoding='utf-8')
  bundle={'schema':SCHEMA,'created_at':datetime.now().astimezone().isoformat(timespec='seconds'),'query':query,'dependency_status':dependency_status,'index_path':str(index_path),'sources':records}; out=workspace/'comparative-bundle.json'; out.write_text(json.dumps(bundle,ensure_ascii=False,indent=2),encoding='utf-8'); print(out)
 except Exception: cleanup(workspace); raise
def rows(data,key):
 value=data.get(key,[])
 if not isinstance(value,list) or any(not isinstance(x,dict) for x in value): raise PipelineError(f'{key}必须是对象数组')
 return value
TABLES={
 '法域与来源':['source_id','jurisdiction','material_type','legal_level','issuer','title','version','effective_from','effective_to','language','source_file','source_locator','confidence','review_status'],
 '制度比较矩阵':['comparison_unit_id','function_dimension','institution_question','alignment_status','comparison_baseline','commonality','difference_summary','functional_impact','confidence','review_status'],
 '法域规则明细':['rule_id','comparison_unit_id','source_id','jurisdiction','rule_summary','original_excerpt','working_translation','subjects','legal_effect','exceptions','procedure','remedy','effective_time','source_locator','confidence','review_status'],
 '共同点与差异':['difference_id','comparison_unit_id','jurisdiction','difference_type','comparison_baseline','reasoning','functional_impact','source_locator','confidence','review_status'],
 '法律效果比较':['effect_id','comparison_unit_id','jurisdiction','legal_effect','conditions','limitations','source_locator','confidence','review_status'],
 '程序与救济':['procedure_id','comparison_unit_id','jurisdiction','procedure_or_remedy','competent_authority','proof_or_condition','outcome','source_locator','confidence','review_status'],
 '时间效力':['time_id','source_id','jurisdiction','version','effective_from','effective_to','transition_rule','verification_status','source_locator','confidence','review_status'],
 '术语对照':['term_id','comparison_unit_id','jurisdiction','original_term','working_translation','alternative_translations','functional_meaning','source_locator','confidence','review_status'],
 '原文与工作译文':['translation_id','source_id','original_excerpt','working_translation','translation_note','source_locator','confidence','review_status'],
 '来源冲突':['conflict_id','source_ids','field','declared_value','document_value','reason','source_locator','review_status'],
 '待复核':['item_id','source_id','comparison_unit_id','field','candidate','reason','source_locator'], '排除材料':['source_id','source_file','type','reason','duplicate_of']}
KEYS={'法域与来源':'materials','制度比较矩阵':'comparison_units','法域规则明细':'jurisdiction_rules','共同点与差异':'differences','法律效果比较':'legal_effects','程序与救济':'procedures_remedies','时间效力':'time_effects','术语对照':'terminology','原文与工作译文':'translations','来源冲突':'source_conflicts','待复核':'review_items','排除材料':'excluded_materials'}
ALIGN={'已对齐','不可直接比较','待人工确认'}; DIFFERENCES={'共同规则','规则更严格','规则更宽松','保护对象不同','适用范围不同','法律效果不同','程序机制不同','救济机制不同','时间效力不同','制度功能不可直接等同','材料缺失','待确认'}
def validate(data,bundle):
 if not isinstance(data,dict): raise PipelineError('analysis-json根节点必须是对象')
 out={value:rows(data,value) for value in KEYS.values()}; valid={x['source_id'] for x in bundle['sources']}; units=set()
 for item in out['comparison_units']:
  value=str(item.get('comparison_unit_id','')).strip()
  if not value or value in units: raise PipelineError('比较单元ID缺失或重复')
  if item.get('alignment_status') not in ALIGN: raise PipelineError('对齐状态不合法')
  units.add(value)
 for key,items in out.items():
  for item in items:
   if item.get('source_id') and item['source_id'] not in valid: raise PipelineError(f'{key}引用未知source_id')
   if item.get('comparison_unit_id') and item['comparison_unit_id'] not in units: raise PipelineError(f'{key}引用未知comparison_unit_id')
   if key not in {'excluded_materials','comparison_units'} and not item.get('source_locator'): raise PipelineError(f'{key}缺少来源定位')
   try: confidence=float(item.get('confidence',1))
   except: confidence=0
   if confidence<.9 and key not in {'excluded_materials','source_conflicts','review_items'}: item['review_status']='待复核'
 for item in out['differences']:
  if item.get('difference_type') not in DIFFERENCES: raise PipelineError('差异类型不合法')
  if item.get('difference_type') in {'规则更严格','规则更宽松'} and not item.get('comparison_baseline'): raise PipelineError('“更严格/更宽松”必须载明比较基准')
 if not isinstance(data.get('conclusions',{}),dict) or not isinstance(data.get('limitations',{}),dict): raise PipelineError('conclusions和limitations必须为对象')
 return out,data['conclusions'],data['limitations']
def style(ws):
 for c in ws[1]: c.fill=PatternFill('solid',fgColor='1F4E78'); c.font=Font(color='FFFFFF',bold=True); c.alignment=Alignment(wrap_text=True)
 for row in ws.iter_rows(min_row=2):
  for c in row: c.alignment=Alignment(vertical='top',wrap_text=True)
 ws.freeze_panes='A2'; ws.auto_filter.ref=ws.dimensions
 for i in range(1,ws.max_column+1): ws.column_dimensions[get_column_letter(i)].width=min(42,max(12,max(len(str(ws.cell(r,i).value or '')) for r in range(1,min(ws.max_row,100)+1))+2))
def add(book,name,cols,data):
 ws=book.create_sheet(name); ws.append(cols)
 for item in data: ws.append([json.dumps(item.get(c),ensure_ascii=False) if isinstance(item.get(c),(dict,list)) else item.get(c,'') for c in cols])
 style(ws)
def make_docx(path,bundle,data,conclusions,limitations):
 doc=Document(); doc.add_heading(bundle['query']['title']+'多法域比较法分析报告',0); doc.add_heading('研究问题与材料范围',1); doc.add_paragraph(bundle['query']['legal_issue']); doc.add_paragraph('法域：'+'、'.join(bundle['query']['jurisdictions'])); doc.add_paragraph('仅分析用户提交材料。工作译文为非官方译本，以原文为准。')
 doc.add_heading('制度比较',1)
 for unit in data['comparison_units']:
  doc.add_heading(str(unit.get('function_dimension','未命名维度')),2); doc.add_paragraph(str(unit.get('difference_summary',''))); doc.add_paragraph('功能影响：'+str(unit.get('functional_impact',''))); table=doc.add_table(rows=1,cols=3); table.style='Table Grid'
  for cell,value in zip(table.rows[0].cells,['法域','规则摘要','定位']): cell.text=value
  for rule in [x for x in data['jurisdiction_rules'] if x.get('comparison_unit_id')==unit.get('comparison_unit_id')]:
   cells=table.add_row().cells; cells[0].text=str(rule.get('jurisdiction','')); cells[1].text=str(rule.get('rule_summary','')); cells[2].text=str(rule.get('source_locator',''))
 doc.add_heading('结论与限制',1); doc.add_paragraph(str(conclusions.get('summary',''))); doc.add_paragraph(str(limitations.get('summary','材料局限、低置信和待复核项不构成确定比较结论。'))); doc.save(path)
def report(args):
 bundle_path=Path(args.comparative_bundle).resolve(); workspace=bundle_path.parent
 if not (workspace/MARKER).is_file(): raise PipelineError('comparative-bundle不在受管工作目录')
 bundle=load_json(bundle_path,'comparative-bundle'); data,conclusions,limitations=validate(load_json(args.analysis_json,'analysis-json'),bundle); existing={str(x.get('source_id')) for x in data['excluded_materials']}
 for source in bundle['sources']:
  if source['status'] in {'重复','无法读取'} and source['source_id'] not in existing: data['excluded_materials'].append({'source_id':source['source_id'],'source_file':source['source_name'],'type':source['status'],'reason':source['conversion'],'duplicate_of':source['duplicate_of']})
 out=Path(args.output_dir).resolve(); out.mkdir(parents=True,exist_ok=True); base=re.sub(r'[\\/:*?"<>|]','_',bundle['query']['title']); xlsx=out/f'{base}_多法域比较法分析底表.xlsx'; docx=out/f'{base}_多法域比较法分析报告.docx'
 if xlsx.exists() or docx.exists(): raise PipelineError('输出已存在，拒绝覆盖')
 book=Workbook(); intro=book.active; intro.title='研究说明'; intro.append(['项目','内容'])
 for row in [('研究题目',bundle['query']['title']),('法律问题',bundle['query']['legal_issue']),('法域','、'.join(bundle['query']['jurisdictions'])),('比较单元数',len(data['comparison_units'])),('说明','仅分析用户材料；工作译文非官方译本；待复核项不构成确定结论')]: intro.append(row)
 style(intro); processing=[{'source_id':x['source_id'],'source_file':x['source_name'],'sha256':x['source_sha256'],'status':x['status'],'conversion':x['conversion'],'chars':x['char_count'],'ocr_review':x['ocr_review_required'],'dependency_status':bundle['dependency_status']} for x in bundle['sources']]; add(book,'材料与处理记录',['source_id','source_file','sha256','status','conversion','chars','ocr_review','dependency_status'],processing)
 for name,cols in TABLES.items(): add(book,name,cols,data[KEYS[name]])
 summary=[('材料数',len([x for x in bundle['sources'] if x['status']=='成功'])),('比较单元数',len(data['comparison_units'])),('待复核单元数',sum(x.get('review_status')=='待复核' for x in data['comparison_units'])),('不可直接比较数',sum(x.get('alignment_status')=='不可直接比较' for x in data['comparison_units']))]; add(book,'统计与口径',['metric','value'],[{'metric':k,'value':v} for k,v in summary]); book.save(xlsx); book.close(); make_docx(docx,bundle,data,conclusions,limitations)
 if args.cleanup: cleanup(workspace)
 print(json.dumps({'xlsx':str(xlsx),'docx':str(docx)},ensure_ascii=False))
def main():
 parser=argparse.ArgumentParser(); sub=parser.add_subparsers(dest='command',required=True)
 p=sub.add_parser('prepare'); p.add_argument('--input',nargs='+',required=True); p.add_argument('--query-json',required=True); p.add_argument('--materials-json',required=True); p.add_argument('--workspace',required=True); p.add_argument('--processing-environment',choices=['local','cloud'],required=True); p.add_argument('--privacy-confirmed',action='store_true'); p.set_defaults(func=prepare)
 r=sub.add_parser('report'); r.add_argument('--comparative-bundle',required=True); r.add_argument('--analysis-json',required=True); r.add_argument('--output-dir',required=True); r.add_argument('--cleanup',action='store_true'); r.set_defaults(func=report)
 args=parser.parse_args()
 try: return args.func(args) or 0
 except (PipelineError,OSError,ValueError,json.JSONDecodeError,zipfile.BadZipFile,subprocess.SubprocessError) as exc:
  if args.command=='report' and args.cleanup:
   try:
    workspace=Path(args.comparative_bundle).resolve().parent
    if (workspace/MARKER).is_file(): cleanup(workspace)
   except Exception: pass
  print(f'错误：{exc}',file=sys.stderr); return 2
if __name__=='__main__': raise SystemExit(main())
