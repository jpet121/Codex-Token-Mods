"""Pure read classification, loss-aware connector trimming and interval coverage."""
import json
import re
import shlex
from routing import instruction_path

READERS={'get-content','gc','cat','head','tail','sed','awk','gawk','nl','jq','yq','curl','wget','grep','rg','bat','more','less','tac','zcat','strings','pdftotext'}
HELPERS={'sort','sort-object','select-object','select-string','where-object','uniq','cut','tr','column','fold','expand','wc'}
DROP=re.compile(r'(?i)^(?:avatar(?:_url)?|thumbnail(?:_url)?|icon(?:_url)?|image_url|logo_url|html|.*_html|rich_text|.*_rich_text|__typename|etag|_links|_meta|color|.*_color|emoji|placeholder)$')


def pipeline(command):
    """Split unquoted pipes, reject execution structure rather than interpreting it."""
    parts=[]; buf=''; quote=None
    for c in command:
        if quote:
            buf+=c
            if c==quote: quote=None
        elif c in "\"'": quote=c; buf+=c
        elif c=='|': parts.append(buf.strip()); buf=''
        elif c in ';&`\n<>': return []
        else: buf+=c
    if quote or '$(' in command or '${' in command: return []
    return parts+[buf.strip()]


def _read_groups(command):
    """Reject instructions, media, execution structure, and non-reader pipelines."""
    if instruction_path(command):
        return None
    if re.search(r'(?i)\.(?:ipynb|png|jpe?g|gif|webp|docx|xlsx|pptx|pdf)\b', command):
        return None
    parts = pipeline(command)
    if not parts:
        return None
    groups = []
    for part in parts:
        try:
            tokens = [token.strip('"\'') for token in shlex.split(part, posix=False)]
        except ValueError:
            return None
        if not tokens or tokens[0].lower() not in READERS | HELPERS:
            return None
        if re.search(
            r'(?i)--files\b|--files-with(?:out)?-matches|--count|'
            r'(?:^|\s)-[lcL]\b|--pre\b|--exec\b',
            part,
        ):
            return None
        groups.append((tokens[0].lower(), tokens[1:]))
    return groups if any(name in READERS for name, _ in groups) else None


def _source_arguments(args):
    """Read source operands and limits without executing shell arguments."""
    positional, limit, tail = [], None, False
    index = 0
    while index < len(args):
        argument = args[index]
        option = argument.lower()
        has_value = index + 1 < len(args)
        if option in ('-literalpath', '-path') and has_value:
            positional.append(args[index + 1])
            index += 2
            continue
        if option in ('-totalcount', '-head', '-first', '-n') and has_value:
            try:
                limit = int(args[index + 1])
            except ValueError:
                return None
            index += 2
            continue
        if option == '-tail' and has_value:
            tail = True
            index += 2
            continue
        if option not in ('-raw', '-encoding', 'utf8', 'utf-8') and not argument.startswith('-'):
            positional.append(argument)
        index += 1
    source = positional[0] if len(positional) == 1 else None
    return source, limit, tail


def read_plan(command):
    groups = _read_groups(command)
    if not groups:
        return None
    source, start, limit, tail = None, 1, None, False
    first, args = groups[0]
    if first == 'sed' and len(args) >= 3 and args[0] == '-n':
        match = re.fullmatch(r'(\d+)(?:,(\d+))?p', args[1])
        if match:
            source, start = args[-1], int(match[1])
            limit = int(match[2] or match[1]) - start + 1
    if first in ('get-content', 'gc', 'cat', 'head', 'tail', 'nl', 'bat'):
        parsed = _source_arguments(args)
        if parsed is None:
            return None
        source, limit, tail = parsed
        tail = tail or first == 'tail'
    for name, args in groups[1:]:
        if name != 'select-object':
            continue
        lower = [argument.lower() for argument in args]
        for key, attribute in (('-skip', 'start'), ('-first', 'limit')):
            if key not in lower:
                continue
            try:
                value = int(args[lower.index(key) + 1])
            except (ValueError, IndexError):
                return None
            if attribute == 'start':
                start = value + 1
            else:
                limit = value
    return dict(source=source, start=start, limit=limit, tail=tail,
                whole=source is not None and limit is None and not tail and len(groups) == 1)


def trim_json(value):
    """Remove only presentation/duplicate metadata; never cap arbitrary long text."""
    if isinstance(value,list): return [trim_json(v) for v in value]
    if isinstance(value,dict):
        out={}
        for k,v in value.items():
            if DROP.fullmatch(k): continue
            if k=='text' and isinstance(v,str):
                try: v=json.dumps(trim_json(json.loads(v)),ensure_ascii=False,indent=2)
                except ValueError: pass
            else: v=trim_json(v)
            out[k]=v
        return out
    return value


def remember(db,scope,source,start,count,total,notes=None):
    row=db.execute('SELECT ranges,total,notes FROM coverage WHERE scope=? AND source=?',(scope,source)).fetchone()
    ranges=json.loads(row[0]) if row else []; previous=sum(b-a for a,b in ranges)
    total=total or (row[1] if row else 0)
    ranges.append([max(1,start),max(1,start)+count]); merged=[]
    for a,b in sorted(ranges):
        if merged and a<=merged[-1][1]: merged[-1][1]=max(b,merged[-1][1])
        else: merged.append([a,b])
    db.execute('INSERT OR REPLACE INTO coverage VALUES(?,?,?,?,?)',(scope,source,json.dumps(merged),total,notes or (row[2] if row else None)))
    return dict(previous_share=previous/total if total else None,lines_seen=sum(b-a for a,b in merged),total_lines=total,notes=notes or (row[2] if row else None))
