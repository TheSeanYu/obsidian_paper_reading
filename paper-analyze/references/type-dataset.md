# Dataset and Data Resource Adapter

Use this adapter when the primary artifact is a dataset, corpus, annotation set, data pipeline, or reusable data resource.

## Recommended narrative

Choose only applicable subsections, normally in this order:

- 数据集定位与缺口
- 数据单元与覆盖范围
- 采集、清洗与筛选流程
- 标注与质量控制
- 数据划分与使用方式
- 许可、偏差与泄漏风险

## Explain

- Define one data unit and every modality, label, timestamp, coordinate frame, or metadata field it contains.
- Report source populations, environments, devices, tasks, coverage, scale, and sampling strategy.
- Trace collection, synchronization, preprocessing, filtering, deduplication, normalization, and exclusion.
- Describe annotation origin, annotator expertise, automatic label generation, adjudication, agreement, uncertainty, and audits.
- Explain train, validation, and test splits, subject or scene separation, recommended protocols, and potential overlap.
- State release format, access conditions, license, privacy treatment, consent, intended uses, and unsupported uses.
- Treat models trained on the data as validation instruments unless a learned model is co-primary.

## Evidence priorities

Prioritize coverage statistics, label quality, missingness, agreement, leakage checks, baseline diversity, scaling behavior, and downstream usefulness. Distinguish quantity from diversity and benchmark performance from data quality.

## Avoid

- Do not organize the note around a baseline model architecture.
- Do not call a convenient split representative without examining its sampling unit.
- Do not omit licensing, privacy, demographic or device bias, or collection artifacts when they constrain reuse.
