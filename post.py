"""Posts the next due reel to Instagram. queue.json = what and when (written from the Mac). state.json = what happened (written here)."""
import json,os,sys,time,subprocess,urllib.request,urllib.parse,urllib.error
from datetime import datetime,timezone,timedelta
API=os.environ.get('IG_API','https://graph.facebook.com/v27.0');TOK=os.environ.get('IG_TOKEN','');WAIT=float(os.environ.get('WAIT','20'));now=datetime.now(timezone.utc)
Q=json.load(open('queue.json'));S=json.load(open('state.json')) if os.path.exists('state.json') else {}
class Bad(Exception):pass
def api(m,p,**k):
    d=urllib.parse.urlencode(k).encode() if m=='POST' else None;u=f'{API}/{p}'+('' if d or not k else '?'+urllib.parse.urlencode(k))
    try:
        with urllib.request.urlopen(urllib.request.Request(u,data=d,method=m,headers={'Authorization':'Bearer '+TOK}),timeout=90) as r:return json.load(r)
    except urllib.error.HTTPError as e:
        t=e.read().decode(errors='replace')
        try:t=json.loads(t)['error'].get('message',t)
        except Exception:pass
        raise Bad(f'{p.split("?")[0]}: HTTP {e.code}: {t[:300].replace(TOK or "~","***")}')
def save(msg):
    json.dump(S,open('state.json','w'),indent=1)
    if os.environ.get('GITHUB_ACTIONS'):
        for c in(['git','add','state.json'],['git','commit','-qm',msg],['git','pull','-q','--rebase'],['git','push','-q']):subprocess.run(c,check=True)
def validate():
    ids=[i['id'] for i in Q['posts']];assert len(ids)==len(set(ids)),'duplicate ids'
    for i in Q['posts']:
        assert datetime.fromisoformat(i['at']).tzinfo,i['id']+': time needs a timezone';assert i['video'].startswith(('https://','http://127.0.0.1')),i['id'];assert 0<len(i['caption'])<=2200 and i['caption'].count('#')<=5,i['id'];assert isinstance(i.get('cover_ms',0),int),i['id'];assert i.get('cover','https://').startswith('https://'),i['id'];assert 'tell' not in i or (i['tell']['on'] in ids and i['tell']['text']),i['id']
def account():
    a=api('GET','me/assigned_instagram_accounts',fields='id,username').get('data',[]);m=[x for x in a if x.get('username')==Q['account']]
    if not m:raise Bad(f"this key cannot see {Q['account']} (it sees: {', '.join(x.get('username','?') for x in a) or 'no accounts'})")
    return m[0]['id']
def check_key():
    try:
        me=account();api('GET',f'{me}/content_publishing_limit',fields='quota_usage')
    except (Bad,urllib.error.URLError,KeyError,TimeoutError) as e:print('KEY PROBLEM:',str(e)[:300]);sys.exit(1)
    print('Key works for',Q['account'],'and is allowed to post')
def tell(i): # "Part X is out" comment on our own earlier reel. Can never stop or undo a post
    t=i.get('tell');s=S[i['id']]
    if not t or s.get('told'):return
    try:s['told']=api('POST',f"{S[t['on']]['media']}/comments",message=t['text']).get('id','yes');print('COMMENTED on',t['on'])
    except Exception as e:s['told']='failed: '+str(e)[:200];print('NO COMMENT on',t['on'],s['told'])
    try:save('comment for '+i['id'])
    except Exception as e:print('comment note not saved',str(e)[:200])
def finish(i,me):
    s=S[i['id']];c=s['container']
    for _ in range(45):
        st=api('GET',c,fields='status_code')['status_code']
        if st!='IN_PROGRESS':break
        time.sleep(WAIT)
    if st=='PUBLISHED':s.update(status='posted',at=now.isoformat());save('posted '+i['id']);return print('already live:',i['id'])
    if st=='IN_PROGRESS':return print('still processing, next run continues:',i['id'])
    if st!='FINISHED':s.pop('container');raise Bad('Instagram could not use the video: '+st)
    r=api('POST',f'{me}/media_publish',creation_id=c);s.update(status='posted',media=r['id'],at=datetime.now(timezone.utc).isoformat());save('posted '+i['id']);print('POSTED',i['id']);tell(i)
def create(i,me):
    s=S.setdefault(i['id'],{'status':'pending','tries':0})
    if not s.get('container'):
        s['container']=api('POST',f'{me}/media',media_type='REELS',video_url=i['video'],caption=i['caption'],is_ai_generated='true',share_to_feed='true',**({'cover_url':i['cover']} if i.get('cover') and not s['tries'] else {'thumb_offset':i['cover_ms']} if i.get('cover_ms') else {}))['id'];save('preparing '+i['id'])
    return s
def prepare(): # loads the next reel into Instagram WITHOUT publishing it
    validate();i=next(i for i in sorted(Q['posts'],key=lambda i:datetime.fromisoformat(i['at'])) if S.get(i['id'],{}).get('status') not in('posted','failed'))
    try:
        s=create(i,account())
        for _ in range(45):
            st=api('GET',s['container'],fields='status_code')['status_code']
            if st!='IN_PROGRESS':break
            time.sleep(WAIT)
        if st in('ERROR','EXPIRED'):s.pop('container');save('test load failed '+i['id'])
    except (Bad,urllib.error.URLError,KeyError,TimeoutError) as e:st=str(e)[:300]
    print('TEST LOAD',i['id'],st,'- not published');sys.exit(st!='FINISHED')
def main():
    validate()
    if not Q.get('live'):return print('Paused: queue is not live. Nothing posted.')
    due=[i for i in sorted(Q['posts'],key=lambda i:datetime.fromisoformat(i['at'])) if datetime.fromisoformat(i['at'])<=now and S.get(i['id'],{}).get('status') not in('posted','failed')]
    if not due:return print('Nothing due.')
    last=max([datetime.fromisoformat(s['at']) for s in S.values() if s.get('status')=='posted'],default=None)
    if last and now-last<timedelta(minutes=Q.get('min_gap_minutes',45)):return print('Waiting for the gap between posts.')
    i=due[0];s=S.setdefault(i['id'],{'status':'pending','tries':0})
    try: # a login problem stops everything but never uses up a reel's tries
        me=account()
    except (Bad,urllib.error.URLError,KeyError,TimeoutError) as e:print('LOGIN PROBLEM',str(e)[:300]);sys.exit(1)
    try:
        create(i,me);finish(i,me)
    except (Bad,urllib.error.URLError,KeyError,TimeoutError) as e:
        s['tries']+=1;s['error']=str(e)[:300]
        if s['tries']>=4:s['status']='failed'
        save('problem with '+i['id']);print('PROBLEM',i['id'],s['tries'],s['error']);sys.exit(1)
if __name__=='__main__':prepare() if '--prepare' in sys.argv else check_key() if '--key' in sys.argv else validate() or print('queue ok',len(Q['posts'])) if '--check' in sys.argv else main()
