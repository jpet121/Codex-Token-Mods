"""Classify reads, trim connector presentation metadata and track interval coverage without losing original evidence."""
import json
import re
import shlex
from routing import instruction_path

READERS={'get-content','gc','cat','head','tail','sed','awk','gawk','nl','jq','yq','curl','wget','grep','rg','bat','more','less','tac','zcat','strings','pdftotext'}
HELPERS={'sort','sort-object','select-object','select-string','where-object','uniq','cut','tr','column','fold','expand','wc'}
DROP=re.compile(r'(?i)^(?:avatar(?:_url)?|thumbnail(?:_url)?|icon(?:_url)?|image_url|logo_url|html|.*_html|rich_text|.*_rich_text|__typename|etag|_links|_meta|color|.*_color|emoji|placeholder)$')


def pipeline_step(c, quote, buf):
    if quote: return (None if c==quote else quote),buf+c,None,False
    if c in "\"'": return c,buf+c,None,False
    if c=='|': return None,'',buf.strip(),False
    return None,buf+c,None,c in ';&`\n<>'


def pipeline(command):
    parts=[]; buf=''; quote=None
    for c in command:
        quote,buf,part,bad=pipeline_step(c,quote,buf)
        if bad: return []
        if part is not None: parts.append(part)
    if quote or '$(' in command or '${' in command: return []
    return parts+[buf.strip()]


def reader_tokens(part):
    try: tokens=[token.strip('"\'') for token in shlex.split(part,posix=False)]
    except ValueError: return None
    if not tokens or tokens[0].lower() not in READERS|HELPERS: return None
    if re.search(r'(?i)--files\b|--files-with(?:out)?-matches|--count|(?:^|\s)-[lcL]\b|--pre\b|--exec\b',part): return None
    return tokens[0].lower(),tokens[1:]


def _read_groups(command):
    if instruction_path(command): return None
    if re.search(r'(?i)\.(?:ipynb|png|jpe?g|gif|webp|docx|xlsx|pptx|pdf)\b',command): return None
    parts=pipeline(command)
    if not parts: return None
    groups=[]
    for part in parts:
        parsed=reader_tokens(part)
        if parsed is None: return None
        groups.append(parsed)
    return groups if any(name in READERS for name,_ in groups) else None


def ordinary_operand(argument):
    return argument.lower() not in ('-raw','-encoding','utf8','utf-8') and not argument.startswith('-')


def option_step(args, index, positional, limit, tail):
    argument=args[index]; option=argument.lower()
    if index+1<len(args):
        if option in ('-literalpath','-path'):
            positional.append(args[index+1]); return index+2,limit,tail
        if option in ('-totalcount','-head','-first','-n'):
            try: return index+2,int(args[index+1]),tail
            except ValueError: return None
        if option=='-tail': return index+2,limit,True
    if ordinary_operand(argument): positional.append(argument)
    return index+1,limit,tail


def _source_arguments(args):
    positional=[]; limit=None; tail=False; index=0
    while index<len(args):
        parsed=option_step(args,index,positional,limit,tail)
        if parsed is None: return None
        index,limit,tail=parsed
    source=positional[0] if len(positional)==1 else None
    return source,limit,tail


def sed_range(args):
    if len(args)<3 or args[0]!='-n': return None
    match=re.fullmatch(r'(\d+)(?:,(\d+))?p',args[1])
    if not match: return None
    start=int(match[1]); count=int(match[2] or match[1])-start+1
    return args[-1],start,count


def initial_read(first, args):
    source,start,limit,tail=None,1,None,False
    if first=='sed':
        parsed=sed_range(args)
        if parsed is not None: source,start,limit=parsed
    if first in ('get-content','gc','cat','head','tail','nl','bat'):
        parsed=_source_arguments(args)
        if parsed is None: return None
        source,limit,tail=parsed
        tail=tail or first=='tail'
    return source,start,limit,tail


def select_limit(args, lower, key):
    try: return int(args[lower.index(key)+1])
    except (ValueError,IndexError): return None


def read_limits(groups, start, limit):
    for name,args in groups:
        if name!='select-object': continue
        lower=[argument.lower() for argument in args]
        for key,attribute in (('-skip','start'),('-first','limit')):
            if key not in lower: continue
            value=select_limit(args,lower,key)
            if value is None: return None
            if attribute=='start': start=value+1
            else: limit=value
    return start,limit


def read_plan(command):
    groups=_read_groups(command)
    if not groups: return None
    parsed=initial_read(*groups[0])
    if parsed is None: return None
    source,start,limit,tail=parsed
    bounds=read_limits(groups[1:],start,limit)
    if bounds is None: return None
    start,limit=bounds
    return dict(source=source,start=start,limit=limit,tail=tail,
                whole=source is not None and limit is None and not tail and len(groups)==1)


def trim_text(value):
    try: return json.dumps(trim_json(json.loads(value)),ensure_ascii=False,indent=2)
    except ValueError: return value


def trim_json(value):
    """Remove only presentation/duplicate metadata; never cap arbitrary long text."""
    if isinstance(value,list): return [trim_json(v) for v in value]
    if not isinstance(value,dict): return value
    out={}
    for k,v in value.items():
        if DROP.fullmatch(k): continue
        if k=='text' and isinstance(v,str):
            v=trim_text(v)
        else: v=trim_json(v)
        out[k]=v
    return out


def merge_ranges(ranges):
    merged=[]
    for a,b in sorted(ranges):
        if merged and a<=merged[-1][1]: merged[-1][1]=max(b,merged[-1][1])
        else: merged.append([a,b])
    return merged


def remember(db, scope, source, start, count, total, notes=None):
    row=db.execute('SELECT ranges,total,notes FROM coverage WHERE scope=? AND source=?',(scope,source)).fetchone()
    raw,stored_total,stored_notes=row or ('[]',0,None)
    ranges=json.loads(raw); previous=sum(b-a for a,b in ranges)
    total=total or stored_total; notes=notes or stored_notes
    ranges.append([max(1,start),max(1,start)+count])
    merged=merge_ranges(ranges)
    db.execute('INSERT OR REPLACE INTO coverage VALUES(?,?,?,?,?)',(scope,source,json.dumps(merged),total,notes))
    return dict(previous_share=previous/total if total else None,lines_seen=sum(b-a for a,b in merged),total_lines=total,notes=notes)
