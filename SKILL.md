---
name: analyze-multijurisdiction-law-materials-skill
description: Analyze user-provided multi-jurisdiction comparative-law materials around one institution or legal issue. Convert each local source to indexed Markdown, align rules by functional dimensions rather than article numbers, preserve original excerpts plus non-official Chinese working translations, and generate a traceable Chinese DOCX report and XLSX audit table. Use for comparative legal research across two or more jurisdictions. Do not scrape legal databases, infer missing law, rank jurisdictions, or give local-law opinions.
---

# 多法域比较法材料分析

只分析用户主动提交的材料。云端 Agent 读取前必须取得明确知情确认；建议先脱敏。不主动检索或补充外部法律材料。

## 工作流

1. 取得研究主题、法律问题、法域列表和每份材料的用户声明。声明缺少法域、材料类型或语言时不处理。
2. Run `prepare` 。TXT和Markdown可直接读取；只要包含其他需转换格式，脚本先检测 MarkItDown，缺失时自动在本机受控虚拟环境安装 `markitdown`。安装失败时不读取需转换的用户材料，不调用在线转换服务。
3. 读取 `comparative-index.json`，再按法域和功能维度读取 Markdown 切片。Read `references/analysis-schema.md` before producing analysis JSON.
4. 按制度目的、适用范围、构成要件、法律效果、例外、程序、救济和时间效力对齐，不得仅因条号或译名相同强行匹配。
5. 关键外文保留原文和来源定位；中文译文只能标为“工作译文（非官方，以原文为准）”。
6. 更严格或更宽松的结论必须写明比较基准。无法确认功能对应时使用`不可直接比较`或`待人工确认`。
7. Run `report ... --cleanup` 生成 DOCX 和 XLSX。报告仅描述差异及可能的功能影响，不评价法域优劣、不构成当地法意见。

```bash
python3 scripts/run_pipeline.py prepare \
  --input FILE_OR_DIRECTORY... --query-json query.json --materials-json materials.json \
  --workspace TEMP_DIR --processing-environment cloud --privacy-confirmed

python3 scripts/run_pipeline.py report \
  --comparative-bundle TEMP_DIR/comparative-bundle.json \
  --analysis-json analysis.json --output-dir OUTPUT_DIR --cleanup
```

## 边界

- 用户声明的法域和材料身份优先；与文件内容冲突时保留两者并标为待复核。
- OCR、低置信翻译或规则对齐（低于0.90）不进入确定性比较结论。
- 未提供的规则只能标为材料缺失，不能表述为某法域不存在该制度。
