#!/usr/bin/env python3
from __future__ import annotations
import argparse, json, re
from pathlib import Path
from collections import defaultdict
try:
    import yaml  # type: ignore
except Exception:
    yaml = None

DEFAULT_CONFIG = Path.home() / ".config" / "paper-analyze.yaml"

def load_config(path: Path | None):
    cfg = {"vault_path": "", "archive_root": "论文"}
    p = (path or DEFAULT_CONFIG).expanduser()
    if p.exists() and yaml:
        cfg.update(yaml.safe_load(p.read_text(encoding='utf-8')) or {})
    if not str(cfg.get("vault_path") or "").strip():
        raise RuntimeError(f"vault_path is required in {p}")
    return cfg

def parse_frontmatter(text: str):
    if not text.startswith('---\n'): return {}
    end = text.find('\n---', 4)
    if end < 0: return {}
    fm = text[4:end]
    out = {}
    for line in fm.splitlines():
        if ':' in line and not line.startswith(' '):
            k,v=line.split(':',1); out[k.strip()]=v.strip().strip('"')
    return out

def score_note(query_terms, path: Path, text: str, fm: dict):
    title = fm.get('title') or path.stem
    hay = text.lower()
    score = 0
    matches=[]
    for q in query_terms:
        ql=q.lower()
        if ql in title.lower(): score += 10; matches.append('title:'+q)
        if ql in (fm.get('authors','').lower()): score += 8; matches.append('author:'+q)
        if ql in (fm.get('domain','').lower()): score += 5; matches.append('domain:'+q)
        if re.search(r'(?m)^\s*-\s*.*'+re.escape(ql), text.lower()): score += 3; matches.append('tag:'+q)
        count = hay.count(ql)
        if count: score += min(count,5); matches.append('content:'+q)
    return score, title, matches[:6]

def main():
    ap=argparse.ArgumentParser(description='Search local Obsidian paper notes')
    ap.add_argument('query', nargs='+')
    ap.add_argument('--config', type=Path)
    ap.add_argument('--limit', type=int, default=20)
    ap.add_argument('--json', action='store_true')
    args=ap.parse_args()
    cfg=load_config(args.config)
    vault=Path(cfg['vault_path']).expanduser().resolve()
    root=vault / cfg.get('archive_root','论文/归档')
    terms=args.query
    results=[]
    for p in root.rglob('*.md'):
        if '/assets/' in p.as_posix(): continue
        try:
            text=p.read_text(encoding='utf-8', errors='ignore')
        except Exception: continue
        sc,title,matches=score_note(terms,p,text,parse_frontmatter(text))
        if sc:
            rel=p.relative_to(vault).with_suffix('').as_posix()
            results.append({'score':sc,'title':title,'path':str(p),'wikilink':f'[[{rel}|{title}]]','matches':matches,'domain':str(p.parent.relative_to(root))})
    results.sort(key=lambda r: r['score'], reverse=True)
    results=results[:args.limit]
    if args.json:
        print(json.dumps({'count':len(results),'results':results}, ensure_ascii=False, indent=2)); return 0
    print(f'## 论文搜索结果：{" ".join(terms)}\n')
    grouped=defaultdict(list)
    for r in results: grouped[r['domain']].append(r)
    for domain, items in grouped.items():
        print(f'### {domain}（{len(items)}篇）\n')
        for i,r in enumerate(items,1):
            print(f'{i}. {r["wikilink"]}')
            print(f'   - 相关性：{r["score"]}')
            print(f'   - 匹配：{", ".join(r["matches"])}\n')
    if not results:
        print('未找到结果。可尝试英文缩写、作者名或扩大关键词。')
    return 0
if __name__=='__main__':
    raise SystemExit(main())
