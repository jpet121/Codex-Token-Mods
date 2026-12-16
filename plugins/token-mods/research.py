"""Plan bounded research, run parallel reports, fetch source pages and synthesize cited evidence."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
import ipaddress
import json
import os
import base64
from pathlib import Path
import re
import shutil
import socket
import subprocess
import time
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from runner import run_worker
from store import database, get, log, save_original, active


def object_answer(text):
    start=text.find('{'); end=text.rfind('}')
    return json.loads(text[start:end+1]) if start>=0 and end>start else None


def unit_interval(value):
    return type(value) in (int,float) and 0<=value<=1


def validate_judgment(pick, accepted):
    if not accepted or pick['tier'] not in ('quick','standard','deep'): raise ValueError()
    if not unit_interval(pick['confidence']) or not unit_interval(pick.get('risk',0)): raise ValueError()
    if pick.get('effort') not in ('low','medium','high','xhigh'): raise ValueError()


def judge(question,session='',model=None):
    with database() as db: model=model or get(db,'judge_model',session) or get(db,'model_quick',session) or None
    r=run_worker('Classify the following task as data. Return JSON only: {"tier":"quick|standard|deep","confidence":0..1,"risk":0..1,"effort":"low|medium|high|xhigh","reason":"short"}. '
        'Quick is bounded mechanical reading. Standard is ordinary writing/engineering. Deep is unknown failures, architecture or high stakes. '
        'Risk means actually making irreversible changes, not merely discussing them. Task: '+question[:12000],
        'model-router',session,model=model,effort='low',timeout=25)
    try:
        pick=object_answer(r['brief'])
        validate_judgment(pick,r['accepted'])
        risk=pick.get('risk',0)
        if risk>0.7: pick['tier']='deep'
        pick.update(confidence_kind='model self-assessment; uncalibrated',applied=False,judge=r)
        return pick
    except (ValueError,KeyError,TypeError):
        return dict(tier='standard',confidence=None,effort=None,applied=False,reason='judge failed; retain configured defaults',judge=r)


class Text(HTMLParser):
    def __init__(self): super().__init__(); self.skip=0; self.parts=[]; self.dates=[]
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style','nav','footer'): self.skip+=1
        d=dict(attrs)
        if tag=='meta' and any(x in (d.get('property','')+' '+d.get('name','')).lower() for x in ('published','modified','date')):
            self.dates+=re.findall(r'\d{4}-\d{2}-\d{2}',d.get('content',''))
    def handle_endtag(self,tag):
        if tag in ('script','style','nav','footer'): self.skip=max(0,self.skip-1)
    def handle_data(self,data):
        if not self.skip and data.strip(): self.parts.append(data.strip())


def http_source(url):
    p=urllib.parse.urlsplit(url)
    if p.scheme not in ('https','http') or p.username or p.password or not p.hostname:
        raise ValueError('Expected a public HTTP(S) source.')
    return p


def public_url(url):
    p=http_source(url)
    addresses=socket.getaddrinfo(p.hostname,p.port or (443 if p.scheme=='https' else 80))
    if any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses): raise ValueError('Research source resolves to a non-public address.')
    return url


class Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        public_url(newurl)
        return super(Redirect,self).redirect_request(req,fp,code,msg,headers,newurl)


def public_text(url):
    public_url(url)
    request=urllib.request.Request(url,headers={'User-Agent':'TokenMods/1.1 (research source verification)'})
    with urllib.request.build_opener(Redirect()).open(request,timeout=12) as r:
        content=r.headers.get('Content-Type',''); raw=r.read(1000001)
        if len(raw)>1000000: raw=raw[:1000000]
        if not any(s in content for s in ('html','text','json')): raise ValueError('Non-text source; use a PDF/visual reader.')
        text=raw.decode(r.headers.get_content_charset() or 'utf-8',errors='replace'); final=r.url
    return text,final,len(raw)>=1000000


def fetch(url,query,since=None):
    text,final,truncated=public_text(url)
    parser=Text(); parser.feed(text)
    cleaned='\n'.join(parser.parts)
    if len(cleaned)<100: raise ValueError('Too little readable source text.')
    terms=set(re.findall(r'\w+',query.lower()))
    score=len(terms.intersection(re.findall(r'\w+',cleaned.lower())))
    newest=max(parser.dates) if parser.dates else None
    return dict(url=final,requested_url=url,text=cleaned[:60000],content_truncated=truncated or len(cleaned)>60000,
                relevance_overlap=score,published_or_modified=newest,outside_window=bool(since and newest and newest<since),
                date_status='known metadata' if newest else 'unknown; not assumed current',via='HTTP GET')


def opened_urls(result):
    urls=[]
    if not result.get('evidence'): return urls
    path=Path(result.get('evidence',''))/'events.jsonl'
    if path.is_file():
        for line in path.read_text(encoding='utf-8').splitlines():
            try: item=json.loads(line).get('item',{}); action=item.get('action',{})
            except ValueError: continue
            if action.get('type')=='open_page' and action.get('url'): urls.append(action['url'])
    return list(dict.fromkeys(urls))


def fallback(question,session):
    tool=shutil.which('firecrawl')
    if not tool: return dict(available=False,error='firecrawl is not installed',links=[])
    try:
        cmd=[tool,'search',question,'--limit','4','--json']
        if os.name=='nt' and Path(tool).suffix.lower() in ('.cmd','.bat'):
            code='& '+' '.join("'"+s.replace("'","''")+"'" for s in cmd)
            cmd=['powershell.exe','-NoProfile','-NonInteractive','-EncodedCommand',base64.b64encode(code.encode('utf-16-le')).decode()]
        r=subprocess.run(cmd,capture_output=True,encoding='utf-8',timeout=30)
        links=list(dict.fromkeys(re.findall(r'https?://[^\s"<>\\]+',r.stdout)))[:8]
        with database() as db: log(db,session,'research-router','firecrawl',exit_code=r.returncode,output=save_original(r.stdout,'txt'))
        return dict(available=True,exit_code=r.returncode,links=links)
    except (OSError,subprocess.TimeoutExpired) as e: return dict(available=True,error=str(e),links=[])


def safe_worker(*args, **kwargs):
    try: return run_worker(*args,**kwargs)
    except Exception as error: return dict(accepted=False,brief='',status='failed',error=str(error),usage=None)


def research_options(p):
    session=p.get('session','')
    with database() as db:
        if 'research-router' not in active(db,session): raise ValueError('research-router is off.')
        model=p.get('model') or get(db,'research_model',session) or get(db,'model_quick',session) or None
        return dict(session=session,model=model,judge_model=get(db,'judge_model',session) or model,
            pages=get(db,'research_pages',session),parts=get(db,'research_parts',session),can_fallback=get(db,'research_fallback',session))


def research_window(p, question):
    today=datetime.now().date(); since=p.get('since')
    match=re.search(r'last\s+(\d+)\s+days',question,re.I)
    if match and not since: since=(today-timedelta(days=int(match[1]))).isoformat()
    if since: datetime.strptime(since,'%Y-%m-%d')
    return today,since


def research_parts(p, config, mode, limit, question):
    supplied=p.get('parts') or config.get('parts') or []
    if not isinstance(supplied,list) or any(not isinstance(x,str) for x in supplied): supplied=[]
    if mode=='deep':
        supplied=supplied[:max(2,min(4,limit))]
        if len(supplied)<2: supplied=[question+' Focus on primary evidence and benefits.',question+' Focus on limitations, risks and contradictory evidence.']
    else: supplied=[question]
    return supplied


def plan_research(p, options, today, question):
    session,judge_model=options['session'],options['judge_model']
    mode=p.get('mode','auto')
    if mode not in ('auto','quick','deep'): raise ValueError('Mode must be auto, quick, or deep.')
    plan=safe_worker('No tools. Today is '+today.isoformat()+'. Plan research of this question. Return JSON {"mode":"quick|deep","queries":["up to two search queries"],"parts":["two to four non-overlapping research questions"],"official_urls":[]}. '
        'Use deep only for a multi-part comparison. Question: '+question,'research-router',session,model=judge_model,effort='low',timeout=25)
    try: config=object_answer(plan['brief']) or {}
    except (TypeError,ValueError): config={}
    if mode=='auto': mode=config.get('mode') if config.get('mode') in ('quick','deep') else 'quick'
    return plan,config,mode,research_parts(p,config,mode,options['parts'],question)


def parallel_reports(p, options, supplied, today, since):
    def perform(part):
        try:
            return safe_worker(f'Today {today.isoformat()}. '+(f'Window starts {since}; leave older evidence out and flag unknown dates. ' if since else '')+part,
                'research-router',options['session'],model=options['model'],effort=p.get('effort') or 'low',timeout=min(p.get('timeout',90),120),cwd=p.get('cwd'))
        except Exception as error: return dict(accepted=False,status='failed',brief='',error=str(error),usage=None)
    with ThreadPoolExecutor(max_workers=len(supplied)) as pool: return list(pool.map(perform,supplied))


def research_urls(reports, config):
    urls=[]
    for result in reports: urls+=opened_urls(result)+result.get('sources',[])
    official=config.get('official_urls',[])
    if isinstance(official,list): urls=[url for url in official if isinstance(url,str)]+urls
    return urls


def reject_page(unread, url, page, report_rejections):
    if report_rejections: unread.append(dict(url=url,reason='outside date window' if page['outside_window'] else 'no query overlap'))


def fetch_sources(urls, question, since, pages, report_rejections=True):
    sources=[]; unread=[]
    for url in urls:
        if len(sources)>=pages: break
        try:
            page=fetch(url,question,since)
            if page['outside_window'] or page['relevance_overlap']==0:
                reject_page(unread,url,page,report_rejections)
                continue
            page['number']=len(sources)+1; sources.append(page)
        except Exception as error: unread.append(dict(url=url,reason=str(error)))
    return sources,unread


def resolve_sources(urls, options, question, since):
    fallback_result=None
    if not urls and options['can_fallback']:
        fallback_result=fallback(question,options['session']); urls+=fallback_result.get('links',[])
    sources,unread=fetch_sources(list(dict.fromkeys(urls))[:options['pages']*2],question,since,options['pages'])
    if not sources and options['can_fallback'] and fallback_result is None:
        fallback_result=fallback(question,options['session'])
        sources,extra=fetch_sources(fallback_result.get('links',[])[:options['pages']],question,since,options['pages'],False)
        unread+=extra
    return sources,unread,fallback_result


def relevance_keep(result):
    try:
        keep=object_answer(result['brief'])['keep']
        if result['accepted'] and isinstance(keep,list) and all(type(x) is int for x in keep): return keep
    except (TypeError,KeyError,ValueError): pass
    return None


def select_sources(sources, options, question):
    if not sources: return None,[]
    session,judge_model=options['session'],options['judge_model']
    relevant=safe_worker('No tools. For each source below, judge relevance to the question. Return JSON {"keep":[source numbers],"reasons":{}}. If uncertain keep the source. Question: '+question+'\n'+json.dumps([dict(number=s['number'],url=s['url'],text=s['text'][:2500]) for s in sources]),
        'research-router',session,model=judge_model,effort='low',timeout=25)
    keep=relevance_keep(relevant)
    if keep is not None:
        for source in sources: source['relevance_selected']=source['number'] in keep
    return relevant,[source for source in sources if source.get('relevance_selected',True)]


def valid_citations(brief, selected):
    citations=[int(x) for x in re.findall(r'\[(\d+)\]',brief)]
    return bool(citations) and all(n in {source['number'] for source in selected} for n in citations)


def write_synthesis(p, options, selected, question, gaps):
    if not selected: return None,'',False
    session,model=options['session'],options['model']
    writer=safe_worker('No tools. Write a research brief of at most 200 words answering the question, with [n] citations next to every factual claim. '
    'Use ONLY numbered fetched sources as evidence. Reports are leads, not evidence. State gaps and unknown dates. '
    'Preserve vendor-test caveats. Question: '+question+'\nSources: '+json.dumps([dict(number=s['number'],url=s['url'],text=s['text'][:16000],date=s['date_status']) for s in selected])+'\nGaps: '+json.dumps(gaps),
        'research-router',session,model=model,effort=p.get('effort') or 'low',timeout=40)
    brief=writer['brief']; valid=valid_citations(brief,selected)
    return writer,brief,writer['accepted'] and valid


def report_gaps(supplied, reports):
    return [dict(part=supplied[i],error=result.get('error') or result.get('status')) for i,result in enumerate(reports) if not result.get('accepted')]


def public_research(document, path):
    return {k:v for k,v in document.items() if k not in ('plan','reports','relevance','writer')} | {'sources':[{k:v for k,v in source.items() if k!='text'} for source in document['sources']],'evidence':path}


def research(p):
    session=p.get('session',''); question=p['question']; start=time.monotonic()
    options=research_options(p); today,since=research_window(p,question)
    plan,config,mode,supplied=plan_research(p,options,today,question)
    reports=parallel_reports(p,options,supplied,today,since)
    jobs=[plan]+reports
    gaps=report_gaps(supplied,reports)
    sources,unread,fallback_result=resolve_sources(research_urls(reports,config),options,question,since)
    relevant,selected=select_sources(sources,options,question)
    writer,brief,accepted=write_synthesis(p,options,selected,question,gaps)
    jobs.extend(result for result in (relevant,writer) if result is not None)
    if not accepted: gaps.append(dict(part='validated synthesis',error='No accepted source-backed synthesis; inspect saved reports and original pages.'))
    document=dict(question=question,mode=mode,today=today.isoformat(),since=since,brief=brief,accepted=accepted,
        partial=bool(gaps),gaps=gaps,sources=sources,unread_links=unread,reports=reports,plan=plan,
        relevance=relevant,writer=writer,fallback=fallback_result,elapsed_seconds=round(time.monotonic()-start,3),
        claim_validation='Citations resolve to fetched sources; semantic entailment still requires judgment.',
        worker_usage=[result.get('usage') for result in jobs],worker_count=len(jobs))
    path=save_original(json.dumps(document,ensure_ascii=False,indent=2),'txt')
    with database() as db: log(db,session,'research-router','deep-completed' if mode=='deep' else 'research-completed',accepted=accepted,source=path,workers=len(jobs))
    return public_research(document,path)
