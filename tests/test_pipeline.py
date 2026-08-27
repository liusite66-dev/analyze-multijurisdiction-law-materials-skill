import hashlib,json,subprocess,sys,tempfile,unittest,zipfile
from pathlib import Path
from docx import Document
from openpyxl import load_workbook

ROOT=Path(__file__).resolve().parents[1]; RUN=ROOT/'scripts/run_pipeline.py'; FIX=ROOT/'tests/fixtures'
class Tests(unittest.TestCase):
 def run_cmd(self,*args,ok=True):
  result=subprocess.run([sys.executable,str(RUN),*map(str,args)],text=True,capture_output=True)
  if ok and result.returncode:self.fail(result.stderr)
  return result
 def analysis(self):
  return {'materials':[{'source_id':'SRC-CN','jurisdiction':'中国','material_type':'法律材料','language':'zh','source_file':'china.txt','source_locator':'SRC-CN-C001','confidence':1,'review_status':'已确认'},{'source_id':'SRC-EU','jurisdiction':'EU','material_type':'法律材料','language':'en','source_file':'eu.txt','source_locator':'SRC-EU-C001','confidence':1,'review_status':'已确认'}], 'comparison_units':[{'comparison_unit_id':'CU-1','function_dimension':'适用条件','institution_question':'跨境传输保障','alignment_status':'已对齐','difference_summary':'均要求保障措施','functional_impact':'两者都以保护为目标','confidence':.99,'review_status':'已确认'}], 'jurisdiction_rules':[{'rule_id':'R1','comparison_unit_id':'CU-1','source_id':'SRC-CN','jurisdiction':'中国','rule_summary':'符合法定条件并告知','original_excerpt':'应当符合法定条件','working_translation':'不适用','source_locator':'SRC-CN-C001','confidence':.99,'review_status':'已确认'},{'rule_id':'R2','comparison_unit_id':'CU-1','source_id':'SRC-EU','jurisdiction':'EU','rule_summary':'需要保障措施','original_excerpt':'required safeguards apply','working_translation':'工作译文（非官方，以原文为准）：需要保障措施','source_locator':'SRC-EU-C001','confidence':.95,'review_status':'已确认'}], 'differences':[{'difference_id':'D1','comparison_unit_id':'CU-1','jurisdiction':'EU','difference_type':'共同规则','reasoning':'均要求保障','functional_impact':'均以保护为核心','source_locator':'SRC-EU-C001','confidence':.95,'review_status':'已确认'}], 'legal_effects':[],'procedures_remedies':[],'time_effects':[],'terminology':[],'translations':[],'source_conflicts':[],'review_items':[],'excluded_materials':[],'conclusions':{'summary':'两法域均有保障机制。'},'limitations':{'summary':'仅为合成材料测试。'}}
 def test_end_to_end_and_cleanup(self):
  with tempfile.TemporaryDirectory() as raw:
   root=Path(raw); corpus=root/'corpus'; corpus.mkdir()
   for name in ('china.txt','eu.txt'): (corpus/name).write_bytes((FIX/name).read_bytes())
   before=hashlib.sha256((corpus/'china.txt').read_bytes()).hexdigest()
   bundle=Path(self.run_cmd('prepare','--input',corpus,'--query-json',FIX/'query.json','--materials-json',FIX/'materials.json','--workspace',root/'work','--processing-environment','local').stdout.strip())
   index=json.loads((root/'work/comparative-index.json').read_text()); self.assertEqual(len(index['sources']),2); self.assertEqual(index['dependency_status'],'not_required_plain_text'); self.assertTrue(all(Path(x['markdown_path']).exists() for x in index['sources']))
   analysis=root/'analysis.json'; analysis.write_text(json.dumps(self.analysis(),ensure_ascii=False)); output=json.loads(self.run_cmd('report','--comparative-bundle',bundle,'--analysis-json',analysis,'--output-dir',root/'out','--cleanup').stdout)
   self.assertFalse((root/'work').exists()); self.assertEqual(before,hashlib.sha256((corpus/'china.txt').read_bytes()).hexdigest())
   book=load_workbook(output['xlsx'],data_only=True); self.assertIn('制度比较矩阵',book.sheetnames); self.assertEqual(book['制度比较矩阵'].max_row,2); book.close()
   doc=Document(output['docx']); self.assertIn('多法域比较法分析报告','\n'.join(p.text for p in doc.paragraphs))
 def test_cloud_confirmation_precedes_dependency_and_input(self):
  with tempfile.TemporaryDirectory() as raw:
   root=Path(raw); result=self.run_cmd('prepare','--input',FIX/'china.txt','--query-json',FIX/'query.json','--materials-json',FIX/'materials.json','--workspace',root/'work','--processing-environment','cloud',ok=False)
   self.assertEqual(result.returncode,2); self.assertFalse((root/'work').exists())
 def test_strictness_without_baseline_rejected(self):
  with tempfile.TemporaryDirectory() as raw:
   root=Path(raw); corpus=root/'corpus'; corpus.mkdir()
   for name in ('china.txt','eu.txt'): (corpus/name).write_bytes((FIX/name).read_bytes())
   bundle=Path(self.run_cmd('prepare','--input',corpus,'--query-json',FIX/'query.json','--materials-json',FIX/'materials.json','--workspace',root/'work','--processing-environment','local').stdout.strip()); data=self.analysis(); data['differences'][0]['difference_type']='规则更严格'; path=root/'bad.json'; path.write_text(json.dumps(data,ensure_ascii=False))
   result=self.run_cmd('report','--comparative-bundle',bundle,'--analysis-json',path,'--output-dir',root/'out','--cleanup',ok=False); self.assertEqual(result.returncode,2); self.assertIn('比较基准',result.stderr); self.assertFalse((root/'work').exists())
 def test_zip_traversal_rejected(self):
  with tempfile.TemporaryDirectory() as raw:
   root=Path(raw); archive=root/'bad.zip'
   with zipfile.ZipFile(archive,'w') as z:z.writestr('../china.txt','x')
   result=self.run_cmd('prepare','--input',archive,'--query-json',FIX/'query.json','--materials-json',FIX/'materials.json','--workspace',root/'work','--processing-environment','local',ok=False); self.assertEqual(result.returncode,2); self.assertIn('路径穿越',result.stderr)
if __name__=='__main__': unittest.main()
