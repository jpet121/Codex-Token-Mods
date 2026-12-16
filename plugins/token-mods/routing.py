"""Extract conservatively and select independent workers without a paid classifier."""
import json
import re


def decision(prompt):
    words = set(re.findall(r'[a-z]+', prompt.lower()))
    high = words & {'architecture','audit','investigate','debug','prove','design','security','concurrency','migration','verify','compare'}
    easy = words & {'extract','format','list','translate','sort','summarize','summarise'}
    changes = words & {'implement','fix','write','change','delete','run','build','deploy','rename'}
    quick = easy and not changes and len(prompt) <= 400
    tier = 'deep' if high else 'quick' if quick else 'standard'
    return dict(tier=tier, effort={'quick':'low','standard':'medium','deep':'high'}[tier],
                confidence=0.8 if tier != 'standard' else None,
                confidence_kind='uncalibrated rule score',
                reason={'deep':'risk/verification vocabulary','quick':'bounded read-only task','standard':'ambiguous or ordinary work; keep defaults'}[tier])


def dictionary_text(value):
    if value.get('type') in ('image','audio','resource_link') or value.get('isError'):
        raise ValueError('media, resource handles, or failed result')
    if value.get('type')=='text': return value.get('text','')
    if 'content' in value: return text_blocks(value['content'])
    return json.dumps(value,ensure_ascii=False,indent=2)


def text_blocks(value):
    if isinstance(value,str): return value
    if isinstance(value,list): return '\n'.join(text_blocks(x) for x in value)
    if isinstance(value,dict): return dictionary_text(value)
    return str(value)


def excerpts(text, query, cap=5000):
    terms = set(re.findall(r'\w+', query.casefold()))
    chunks = []
    # Fixed chunks bound memory even for JSON on one enormous line.
    for number, line in enumerate(text.splitlines(), 1):
        for offset in range(0, len(line), 1200):
            part = line[offset:offset + 1200]
            score = len(terms.intersection(re.findall(r'\w+', part.casefold())))
            chunks.append((score, number, offset, part))
    selected, used = [], 0
    for score, number, offset, part in sorted(chunks, key=lambda x: (-x[0], x[1], x[2])):
        entry = f'L{number} char {offset}: {part}'
        if used + len(entry) > cap:
            continue
        selected.append((number, offset, entry)); used += len(entry) + 1
        if used >= cap - 200:
            break
    return '\n'.join(x[2] for x in sorted(selected))


PAGING = re.compile(r'^(page|page_number|current_page|per_page|page_size|page_count|pages|total_pages|count|total|total_count|has_more|has_next|has_next_page|next_page|next_page_token|next_cursor|cursor|offset|limit)$', re.I)


def embedded_paging(key, value, name, out):
    if key!='text' or not isinstance(value,str) or not value.lstrip().startswith(('{','[')): return
    try: paging(json.loads(value),name,out)
    except ValueError: pass


def paging_children(value, prefix):
    if isinstance(value,dict):
        for key,child in value.items(): yield key,prefix+'.'+key if prefix else key,child
    elif isinstance(value,list):
        for index,child in enumerate(value): yield None,prefix+f'[{index}]',child


def paging(value, prefix='', out=None):
    out={} if out is None else out
    for key,name,child in paging_children(value,prefix):
        if key is not None and PAGING.match(key) and not isinstance(child,(dict,list)): out[name]=child
        elif isinstance(child,(dict,list)): paging(child,name,out)
        else: embedded_paging(key,child,name,out)
    return out


def instruction_path(text):
    return bool(re.search(r'(?i)(?:AGENTS|CLAUDE|SKILL)\.md|[/\\]skills[/\\]|[/\\]memor(?:y|ies)[/\\]|settings(?:\.local)?\.json|switches\.json|config\.toml', text))
