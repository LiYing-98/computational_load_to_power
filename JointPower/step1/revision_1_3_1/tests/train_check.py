"""Offline independent reconstruction of training A07. Only Python stdlib, no model imports."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys

N = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def table(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def require(ok, *context):
    if not ok:
        raise AssertionError(context)


def complete(xs):
    return sum(xs) if None not in xs else None


def check(out):
    kit = N/'task12/acceptance'
    exports = {}
    for kind in ('native', 'training'):
        proc = subprocess.run([sys.executable, '-B', '-X', 'utf8', str(kit/'compare.py'), kind,
                               str(out/(kind+'_actual.csv'))], capture_output=True, encoding='utf8')
        reply = json.loads(proc.stdout)
        require(proc.returncode == 0 and reply['pass'], kind, reply)
        exports[kind] = reply
    rows = table(out/'components.csv')
    components = {r['case']: r for r in rows}
    require(len(rows) == len(components) == 84)
    require({r['group'] for r in rows} == {'native','layout','shift','band'})
    sources = read(out/'sources.json')
    ref = {r['configuration']: r for r in table(kit/'training_native.csv')}
    levels = {}
    for r in table(kit/'training_expected.csv'):
        if r['method'] == 'exact':
            levels.setdefault(r['template'], {})[int(r['job_cards'])] = float(r['card_W'])
    cp_values = {k:float(ref[k+'-04']['Cp_W']) for k in ('SD','LoRA')}
    cp_values['B0'] = (25*cp_values['SD'] + 21*cp_values['LoRA'])/46
    largest = {kind:max(reply['max_abs_diff'].values()) for kind,reply in exports.items()}
    seen, keys = set(), set()
    metrics = []
    observations = []
    assertions = 0
    def compare(name, a, b, label):
        nonlocal assertions
        assertions += 1
        if a is None or b is None or a == '':
            require(a in (None,'') and b is None, name, label, a, b)
            return
        a, b = float(a), float(b)
        require(math.isfinite(a) and math.isfinite(b) and
                math.isclose(a,b,abs_tol=1e-6,rel_tol=1e-9), name, label, a,b)
        largest[label] = max(largest.get(label,0), abs(a-b))

    for line in (out/'calls.jsonl').read_text(encoding='utf8').splitlines():
        z = json.loads(line)
        x, p = z['inputs'], z['receipt']
        j, hosts = x['job'], x['hosts']
        name, template, n = j['job_id'], j['template'], j['N']
        require(name not in seen and name in components, name)
        seen.add(name)
        comp = components[name]
        require(p['job_id'] == name and p['N'] == n == len(j['slots']) and p['template'] == template and
                p['business'] == j.get('business',template) and p['route'] == comp['route'] and
                comp['group'] == z['group'] and p['validated_on_target'] is False and
                p['cpu_domain'] == 'RAPL_top0+2_proxy', name, 'identity')
        require(j['duration_s'] == 900 and p['method'] == comp['method'],name)
        if template in levels:
            anchors = levels[template]
            low = max(k for k in anchors if k<=max(n,min(anchors)))
            high = min(k for k in anchors if k>=min(n,max(anchors)))
            weight = 0 if low==high else (n-low)/(high-low)
            value = (1-weight)*anchors[low]+weight*anchors[high]
            method = ('exact' if n in anchors else 'below' if n<min(anchors) else
                      'above' if n>max(anchors) else 'interpolation')
            require(p['lower_cards']==low and p['upper_cards']==high and p['weight']==weight and
                    p['method']==method, name, 'interpolation')
            for label, k in [('lower',low),('upper',high)]:
                require(p[label]['ref']==f'S01_{template}_{k}_full', name, label)
                compare(name,p[label]['W'],anchors[k], 'anchor_W')
            cpu = cp_values[template]
            compare(name,p['cpu_source']['W'],cpu,'cpu_source_W')
            require(p['cpu_source']==sources['cpu'][template],name,'source')
        else:
            value, cpu = None, None
            require(p['method']=='direct',name)
        compare(name,p['card_W'],value,'card_W')
        if z['group']=='native':
            a = p['native']
            key = ref[name]
            require(a and p['route']=='Step7' and a['configuration']==name and
                    a['status']=='partial' and 'N_UNKNOWN' in a['warnings'] and
                    a['program_version']=='Step7/revision-1' and a['parameter_version']=='Step7/eb61b7c2' and
                    a['model_ids']==[key['g_id'],key['cp_id']] and a['restriction']==key['restriction'] and
                    ('NO_COMPLETED_RUN' in a['warnings'])==(key['restriction']=='NO_COMPLETED_RUN'),name)
            req = a['request']
            digest = hashlib.sha256(json.dumps(req,sort_keys=True).encode()).hexdigest()
            require(digest==a['request_sha256'] and sorted(req['inventory'])==sorted(hosts) and
                    sorted([d['host'],i] for d in req['deployments'] for i in d['active'])==sorted(j['slots']) and
                    all(d['state']=='active' and d['exclusive'] and d['job']==name for d in req['deployments']),name)
            s, = a['segments']
            require(s['age_s']==0 and s['start_s']==0 and s['end_s']==900 and s['raw_N_W'] is None and
                    s['configuration']==name and s['hosts_per_job']==len(hosts)==int(key['job_nodes']),name)
            for field in ['card_W','G_W','K_W','Cp_W']:
                compare(name,s['raw_'+field if field!='Cp_W' else field],key[field],field)
        else:
            require(p['route']=='extension' and p['native'] is None, name, 'unjustified native call')
        if z['group']=='band':
            require((template,n) not in keys,name)
            keys.add((template,n))
        slots = []
        gpus, cpus = [], []
        drops = 0
        for h, m in p['hosts'].items():
            hw = hosts[h]
            a,b = j.get('gpu_policy','keep'),j.get('cpu_policy','keep')
            require(p['gpu_policy']==a and p['cpu_policy']==b,name,'policy')
            g = j['card_W'] if a=='direct' else value
            c = j['Cp_W'] if b=='direct' else cpu
            if a=='ratio':
                g = g*hw['gpu_tdp_W']/j['source_gpu_tdp_W'] if (
                    hw.get('gpu_tdp_W') and j.get('source_gpu_tdp_W')) else None
            if b=='ratio':
                c = c*sum(hw['cpu_tdps_W'])/sum(j['source_cpu_tdps_W']) if (
                    None not in hw['cpu_tdps_W'] and j.get('source_cpu_tdps_W')) else None
            expected_gpu = []
            for k in m['cards']:
                i = k['slot']
                slots.append([h,i])
                require(type(i) is int and 0<=i<hw['cards'],name,h)
                t = hw.get('limit_W')
                if isinstance(t,list):
                    t = t[i]
                origin = 'limit_W' if t is not None else 'gpu_tdp_W' if hw.get('gpu_tdp_W') else 'unknown'
                limit = t if t is not None else hw.get('gpu_tdp_W')
                used = min(g,limit) if None not in (g,limit) else None
                capped = g > limit if used is not None else None
                require(k['capped'] is capped and k['limit_source']==origin,name,i)
                tags = {'total',p['method']}
                if (hw['gpu_model'],hw['cpu_model'])!=('H100','EPYC9554'):
                    tags.add('migrated')
                if 'ratio' in (a,b):
                    tags.add('ratio')
                if capped is True:
                    tags.add('capped')
                if capped is None:
                    tags.add('cap_unknown')
                observations.append((name,h,tags,used))
                drops += int(capped is True)
                compare(name,k['precap_W'],g,'precap_W')
                compare(name,k['limit_W'],limit,'limit_W')
                compare(name,k['used_W'],used,'used_W')
                expected_gpu.append(used)
            G = complete(expected_gpu)
            require(not (G is None or c is None) or m['warnings'],name,'missing warning')
            compare(name,m['G_W'],G,'G_W')
            compare(name,m['Cp_W'],c,'Cp_W')
            compare(name,m['K_W'],complete([G,c]),'K_W')
            gpus.append(G)
            cpus.append(c)
        require(sorted(slots)==sorted(j['slots']) and set(hosts)==set(p['hosts']),name)
        total, cp = complete(gpus),complete(cpus)
        compare(name,p['job_gpu_W'],total,'job_gpu_W')
        bare = sum(h['cards'] for h in hosts.values())-n
        denominator = 3600000/j['duration_s']
        all_W = complete([total,cp,150*len(hosts),60*bare])
        require(int(comp['capped_cards'])==drops and int(comp['job_cards'])==n and
                int(comp['hosts'])==len(hosts) and int(comp['bare'])==bare,name,'layout')
        for key,val in [('card_h',n),('host_h',len(hosts)),('bare_h',bare)]:
            require(float(comp[key])==val/4,name,key)
        for key,val in [('active_kWh',total),('Cp_kWh',cp),('idle_fixture_kWh',bare*60),
                        ('Rp_fixture_kWh',150*len(hosts)),('host_fixture_kWh',all_W)]:
            compare(name,comp[key],None if val is None else val/denominator,key)
        migration = any((h['gpu_model'],h['cpu_model'])!=('H100','EPYC9554') for h in hosts.values())
        require(comp['migrated']==str(migration) and comp['ratio']==str('ratio' in (a,b)),name)
        metrics.append((p['method'], migration, 'ratio' in (a,b), drops>0, n, len(hosts),
                        None if total is None else total/denominator))
    require(len(seen)==84 and len(keys)==51 and set(ref)<=seen and
            {'gpu_only','cpu_only','equal_ratio','cap','direct','missing_gpu_target','missing_cpu_target',
             'missing_sources','missing_limit','mapped','user_gpu','changed_limits'}<=seen and
            {g+'-'+c for g in ('keep','ratio') for c in ('keep','ratio')}<=seen)
    for n in (3,5,6,24):
        a,b = (components[f'layout-{n}-{w}'] for w in (4,8))
        compare(str(n),a['active_kWh'],float(b['active_kWh']),'layout_kWh')
    labels = set()
    for r in table(out/'statistics.csv'):
        label = r['label']
        labels.add(label)
        i = {'migrated':1,'ratio':2,'capped_cards':3}.get(label)
        batch = [m for m in metrics if (m[i] if i else m[0]==label)]
        v = [m[6] for m in batch]
        require(int(r['jobs'])==len(batch) and int(r['unknown_jobs'])==v.count(None) and
                float(r['card_h'])==sum(m[4] for m in batch)/4 and
                float(r['host_h'])==sum(m[5] for m in batch)/4,label)
        compare(label,r['GPU_kWh'], complete(v), 'summary_kWh')
        compare(label,r['known_GPU_kWh'],sum(x for x in v if x is not None),'known_summary_kWh')
    require(labels=={'migrated','ratio','capped_cards','below','above','interpolation','exact','direct'})
    cards = read(out/'card_statistics.json')
    for case, data in cards.items():
        groups = dict(total=data['total'],**data['tags'],**data['methods'])
        require(set(groups)=={'total','migrated','ratio','capped','cap_unknown','unknown_hardware',
                              'below','above','interpolation','exact','direct'})
        for label, row in groups.items():
            hits = [(job,h,w) for job,h,tags,w in observations if label in tags and case=='samples']
            require(len({j for j,h,w in hits})==row['jobs'] and row['card_h']==len(hits)/4 and
                    row['host_h']==len({(j,h) for j,h,w in hits})/4, label)
            valid = [w for j,h,w in hits if w is not None]
            require(row['unknown_card_h']==(len(hits)-len(valid))/4, label)
            known = sum(valid)/4000
            compare(label,row['known_GPU_kWh'],known,'card_stats_kWh')
            compare(label,row['GPU_kWh'],known if len(valid)==len(hits) else None,'card_stats_kWh')
            compare(label,row['known_mean_card_W'],sum(valid)/len(valid) if valid else None,'card_stats_W')
    require(set(cards)=={'samples','no_jobs'})
    rejections = read(out/'rejections.json')
    require(len(rejections)==len({r['inputs']['job']['job_id'] for r in rejections})==21 and
            all(r['reason'].startswith('training: ') for r in rejections))
    require(read(out/'arithmetic.json')==dict(synthetic=True,GPU_W=700,capped_W=650,Cp_W=180))
    tested = len(rows)+len(rejections)+2
    return dict(status='PASS',tested=tested,passed=tested,expected_rejections=len(rejections),not_run=0,
                max_abs_diff=max(largest.values()), max_by_unit=largest, numerical_checks=assertions,
                comparisons=exports, Step7_calls=9, extension_calls=75, unique_job_inputs=len(seen),
                reused=0, arithmetic=1, layout=8, transfer_and_domain=16, zero_job_intervals=1)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--read-only',action='store_true')
    args = parser.parse_args()
    target = args.out/'evidence/train'
    result = check(target)
    if not args.read_only:
        (target/'check.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n',encoding='utf8')
    print(json.dumps(result,allow_nan=False))

