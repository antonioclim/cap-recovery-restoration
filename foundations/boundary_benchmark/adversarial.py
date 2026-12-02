import sys,json,copy,tempfile,hashlib
from pathlib import Path
import model,native,boundary_pcec as bp,boundary_checker as bc
from benchmark import write_json
from ledger_domain import read_design,arch,activate_ledger
ROOT=Path(__file__).parent

def need(ok,msg):
    if not ok:raise RuntimeError(msg)

def main(out):
    lock=(ROOT/'ADVERSARIAL_LOCK.txt').read_text().split();need(hashlib.sha256((ROOT/lock[1]).read_bytes()).hexdigest()==lock[0],'fixture lock')
    d=read_design();v=d['variants'];contract=d['contract'];a=arch(v[0],d);b=arch(v[2],d);c=arch(v[4],d);tests=[]
    def rejects(name,fn):
        try:fn()
        except (ValueError,RuntimeError,KeyError,TypeError) as e:tests.append({'test':name,'result':'REJECTED','message':str(e)});return
        raise RuntimeError('invalid case accepted: '+name)
    same=bp.make_packet(a,a,contract);loss=bp.make_packet(a,b,contract);good=bp.make_packet(a,c,contract);limited=bp.make_packet(b,b,contract)
    need(bc.check(a,b,contract,loss)=='LOSS' and bc.check(a,c,contract,good)=='PRESERVED','decision discrepancy')
    for name,pkt,old,new,mut in [
        ('omit_old_positive',same,a,a,lambda x:x['old']['positive'].pop()),
        ('omit_old_negative',limited,b,b,lambda x:x['old']['negative'].pop()),
        ('omit_new_obligation',same,a,a,lambda x:x['new'].pop()),
        ('duplicate_old_row',same,a,a,lambda x:x['old']['positive'].append(copy.deepcopy(x['old']['positive'][0]))),
        ('wrong_contract',same,a,a,lambda x:x.__setitem__('contract_sha','0'*64)),
        ('wrong_model',same,a,a,lambda x:x.__setitem__('old_sha','0'*64)),
        ('truncated_negative_layer',limited,b,b,lambda x:x['old']['negative'][0]['proof']['layers'].pop())]:
        p=copy.deepcopy(pkt);mut(p);rejects(name,lambda:bc.check(old,new,contract,p))
    unknown=copy.deepcopy(same);unknown['new'][0]['proof']=None;need(bc.check(a,a,contract,unknown)=='UNKNOWN','unknown conflated with no')
    p=native.make(4);newp=native.transform(p,'simplify')
    with tempfile.TemporaryDirectory(prefix='cap5b-native-') as name:
        w=Path(name);s=w/'base';native.build_stage(s,p,a);bp.activate(w,s,same,contract,a,a)
        q=w/'regression';native.build_stage(q,newp,b);rejects('native_loss',lambda:bp.activate(w,q,loss,contract,a,b));need((w/'CURRENT').read_text().strip()=='base','loss activated')
        q=w/'unknown';native.build_stage(q,newp,a);rejects('native_unknown',lambda:bp.activate(w,q,unknown,contract,a,a));need((w/'CURRENT').read_text().strip()=='base','unknown activated')
        q=w/'equivalent';native.build_stage(q,newp,a);bp.activate(w,q,same,contract,a,a);need((w/'CURRENT').read_text().strip()=='equivalent','equivalent rejected')
        q=w/'compound';native.build_stage(q,newp,c);bp.activate(w,q,good,contract,a,c);need((w/'CURRENT').read_text().strip()=='compound','compound rejected')
        q=w/'stale';native.build_stage(q,newp,a);rejects('stale_active_architecture',lambda:bp.activate(w,q,same,contract,a,a));need((w/'CURRENT').read_text().strip()=='compound','stale activated')
        q=w/'wrong_catalogue';native.build_stage(q,newp,c);ct=dict(contract,contexts=[1,2]);pkt=bp.make_packet(c,c,ct);rejects('changed_catalogue_valid_packet',lambda:bp.activate(w,q,pkt,ct,c,c));need((w/'CURRENT').read_text().strip()=='compound','changed catalogue activated')
        tests.append({'test':'native_boundary_activation','result':'PASS','message':'base, equivalent, compound accepted; losses and unknown rejected'})
    with tempfile.TemporaryDirectory(prefix='cap5b-ledger-adversarial-') as name:
        w=Path(name);activate_ledger(w,'base',v[0],contract,a,a,same);activate_ledger(w,'compound',v[4],contract,a,c,good)
        rejects('ledger_stale_active',lambda:activate_ledger(w,'stale',v[0],contract,a,a,same));need((w/'CURRENT').read_text().strip()=='compound','ledger stale activated')
        ct=dict(contract,contexts=[1,2]);pkt=bp.make_packet(c,c,ct);rejects('ledger_changed_catalogue',lambda:activate_ledger(w,'changed',v[4],ct,c,c,pkt))
        pkt=bp.make_packet(c,c,contract);pkt['new'][0]['proof']=None;rejects('ledger_unknown',lambda:activate_ledger(w,'unknown',v[4],contract,c,c,pkt))
    trap={'d':6,'rules':[[15,1,1],[19,1,1],[44,1,1]],'cap':2,'budget':[2,2],'obs':list(range(6))}
    s,p=bp.exact(trap,63);g,w=model.greedy(trap,63);need(s and not g and bc.verify(trap,63,p),'greedy trap construction');tests.append({'test':'greedy_feasible_unknown','result':'PASS','message':f'greedy {w}; exact {p["selected"]}'})
    write_json(out,{'mode_optimized':not __debug__,'tests':tests,'rejections':sum(x['result']=='REJECTED' for x in tests),'positive':sum(x['result']=='PASS' for x in tests)});print('PASS',len(tests),'tests')
if __name__=='__main__':main(sys.argv[1])
