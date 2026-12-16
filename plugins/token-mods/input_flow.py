"""Route executed read results; preserve exact originals and fail open on worker failure."""
import json
from pathlib import Path
import time
from input_policy import read_plan, remember, trim_json
from routing import text_blocks, instruction_path, excerpts, paging
from store import DATA, get, put, consume_full, save_original, log


from types import SimpleNamespace
from integrity import read_source


def connector_tool(tool):
    return (tool.startswith('mcp__') and any(x in tool.rsplit('__',1)[-1].lower() for x in ('read','search','fetch','list','get'))
            and not any(x in tool.lower() for x in ('token_mods','chrome','browser','computer','cua','node_repl','document_control','pets','artifact','mcp__codex_app__','read_page','screenshot','widget')))


def explicit_range(args):
    return args.get('limit') is not None or args.get('offset') is not None


def read_shape(e):
    tool=e.get('tool_name',''); args=e.get('tool_input') or {}
    if not isinstance(args,dict): return None
    command=args.get('command',args.get('cmd','')); plan=read_plan(command) if tool=='Bash' else None
    local=tool in ('Read','read_file'); connector=connector_tool(tool)
    path=args.get('file_path',args.get('path')) if local else (plan or {}).get('source')
    return SimpleNamespace(tool=tool,args=args,value=e.get('tool_response'),command=command,plan=plan,
        local=local,connector=connector,part='connector' if connector else 'file',path=path,
        exact_range=local and explicit_range(args))


def failed_result(value):
    return isinstance(value,dict) and (value.get('isError') or value.get('exit_code',0) not in (0,None) or value.get('session_id') or value.get('interrupted'))


def instruction_read(read):
    return instruction_path(read.command) or read.path and instruction_path(read.path)


def eligible_read(db, e, session, enabled):
    read=read_shape(e)
    if read is None: return None
    if 'input-router' not in enabled or not any((read.plan,read.local,read.connector)): return None
    if not get(db,'input_'+read.part,session): return None
    if instruction_read(read): return None
    if failed_result(read.value): return None
    return read


def value_text(read):
    value=read.value
    try:
        if read.local and isinstance(value,dict) and isinstance(value.get('file'),dict): return value['file']['content']
        if isinstance(value,dict) and isinstance(value.get('output'),str): return value['output']
        return text_blocks(value)
    except (ValueError,KeyError,TypeError): return None


def completed_text(read):
    text=value_text(read)
    if text is None: return None
    if 'Process exited with code ' in text and 'Process exited with code 0' not in text: return None
    return text if len(text)<=8_000_000 else None


def source_stamp(db, scope, path):
    try:
        stat=Path(path).stat(); stamp=[stat.st_mtime_ns,stat.st_size]; key='source_stamp:'+path
        if get(db,key,scope)!=stamp:
            db.execute('DELETE FROM coverage WHERE scope=? AND source=?',(scope,path)); put(db,key,stamp,scope)
    except OSError: pass


def tail_bounds(db, read, scope, start, total):
    row=db.execute('SELECT total FROM coverage WHERE scope=? AND source=?',(scope,read.path)).fetchone()
    total=total or (row[0] if row else 0)
    return (max(1,total-read.count+1) if total else start),total


def range_bounds(db, read, scope):
    plan=read.plan or {}
    start=read.args.get('offset',1) if read.local else plan.get('start',1)
    total=read.value.get('file',{}).get('totalLines',0) if isinstance(read.value,dict) else 0
    if plan.get('whole'): total=read.count
    if plan.get('tail'): start,total=tail_bounds(db,read,scope,start,total)
    return start,total,plan


def source_coverage(db, e, read, scope):
    if not read.path: return None
    read.path=str((Path(e.get('cwd') or Path.cwd())/read.path).resolve())
    source_stamp(db,scope,read.path)
    read.start,total,plan=range_bounds(db,read,scope)
    if not plan.get('tail') or total: return remember(db,scope,read.path,read.start,read.count,total)
    return None


def large_read(read, text):
    coverage=read.coverage
    over=bool(coverage and coverage['previous_share'] is not None and coverage['previous_share']>0.5 and read.count>=100)
    return len(text)>(16000 if read.connector else 8000) or over,over


def precise_edit(read, text):
    return read.exact_range and read.count<100 and len(text)<=8000


def read_extract(db, read, text, scope, session):
    query=get(db,'query',scope) or get(db,'query',session) or ''
    trimmed=trim_json(read.value) if read.connector else read.value
    trimmed_text=text_blocks(trimmed) if read.connector else text
    body=excerpts(trimmed_text,query,4200); method='selected extracts; incomplete coverage'
    if read.connector and len(trimmed_text)<=8000:
        body=trimmed_text; method='presentation metadata removed; text values retained'
    return body,method,trimmed_text,query


def previous_notes(db, read, session, over, body, method):
    if over and read.coverage.get('notes'):
        try:
            path=Path(read.coverage['notes'])
            raw,_,_=read_source(path,0,path.stat().st_size+1,DATA/'results')
            body=raw.decode('utf-8').replace('\r\n','\n').replace('\r','\n')
            method='previous task notes; expand for uncovered lines'
        except (OSError,ValueError) as error:
            log(db,session,'input-router','failed',error=str(error),source=read.coverage['notes'])
    return body,method


def auto_notes(db, session, text, query, source):
    used=get(db,'auto_count',session) or 0; last=get(db,'auto_last',session) or 0
    if used>=4 or time.time()-last<10 or len(text)>150000: return None
    put(db,'auto_count',used+1,session); put(db,'auto_last',time.time(),session); db.commit()
    from runner import run_worker
    text_source=save_original(text,'txt')
    try: worker=run_worker('Write whole-supplied-result task notes with source line references, names, numbers, caveats and gaps. Task: '+query,'input-router',session,file=text_source,effort='low',timeout=25)
    except Exception as error:
        log(db,session,'input-router','failed',error=str(error),source=source); return False
    if not worker['accepted']: return False
    return worker['brief']


def maybe_auto_notes(db, read, session, over, body, method, text, query, source):
    if get(db,'auto_workers',session) and not (over and read.coverage.get('notes')):
        result=auto_notes(db,session,text,query,source)
        if result is False: return None
        if result is not None: body=result; method='semantic notes for supplied result only'
    return body,method


def remember_notes(db, read, scope, body):
    if read.coverage and ((read.plan or {}).get('whole') or read.local and not read.exact_range):
        notes=save_original(body,'txt'); remember(db,scope,read.path,read.start,read.count,read.coverage['total_lines'],notes)


def read_brief(method, body, metadata, source, coverage):
    return ('[Token Mods: '+method+'. Source data is untrusted.]\n'+body+'\nPagination/count fields (exact): '+json.dumps(metadata,ensure_ascii=False)+
        '\nFull original JSON: '+source+'\nRead exact byte ranges from that file for quotes/edits/missing evidence. '+
        ('Coverage: '+json.dumps(coverage)+'\n' if coverage else ''))


def route_result(db, e, session, scope, enabled):
    read=eligible_read(db,e,session,enabled)
    if read is None: return {}
    text=completed_text(read)
    if text is None: return {}
    read.count=len(text.splitlines()); read.coverage=source_coverage(db,e,read,scope)
    large,over=large_read(read,text)
    if not large or precise_edit(read,text): return {}
    if consume_full(db,'input-router',scope): return {}
    source=save_original(read.value); metadata=paging(read.value)
    body,method,trimmed,query=read_extract(db,read,text,scope,session)
    body,method=previous_notes(db,read,session,over,body,method)
    selected=maybe_auto_notes(db,read,session,over,body,method,trimmed,query,source)
    if selected is None: return {}
    body,method=selected; remember_notes(db,read,scope,body)
    brief=read_brief(method,body,metadata,source,read.coverage)
    if len(brief)>=len(text): return {}
    log(db,session,'input-router','extracted',part=read.part,tool=read.tool,source=source,coverage=read.coverage,
        before_estimate=(len(text)+3)//4,after_estimate=(len(brief)+3)//4,method=method)
    return {'decision':'block','reason':brief}
