# Analysis JSON
顶层字段：`materials`、`comparison_units`、`jurisdiction_rules`、`differences`、`legal_effects`、`procedures_remedies`、`time_effects`、`terminology`、`translations`、`source_conflicts`、`review_items`、`excluded_materials`、`conclusions`、`limitations`。除后两项外均为对象数组。

`comparison_units` 每项包含 `comparison_unit_id, function_dimension, institution_question, alignment_status, difference_summary, functional_impact, confidence, review_status`。`alignment_status` 只能为 `已对齐`、`不可直接比较`或`待人工确认`。

`jurisdiction_rules` 每项包含 `rule_id, comparison_unit_id, source_id, jurisdiction, rule_summary, original_excerpt, working_translation, subjects, legal_effect, exceptions, procedure, remedy, effective_time, source_locator, confidence, review_status`。

`differences` 包含 `difference_id, comparison_unit_id, jurisdiction, difference_type, comparison_baseline, reasoning, functional_impact, source_locator, confidence, review_status`。`规则更严格`和`规则更宽松`必须供给 `comparison_baseline`。
每个与材料有关的记录必须使用 `source_id` 和 `source_locator`。工作译文必须记录“非官方，以原文为准”。低于0.90的置信度且未经用户确认时由脚本标为`待复核`。
