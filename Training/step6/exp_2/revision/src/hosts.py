"""T03. Reconstruct the archived valid intervals; no sensor or model access."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from decimal import Decimal as D, getcontext
from itertools import combinations
from pathlib import Path
from statistics import median
import csv
import hashlib
import json
import re

getcontext().prec = 40
WITHIN, ACROSS = 'same_run_other_code', 'same_profile_other_code'
PIN = {
    'audit/prior_runs.csv': '15fdfd1be3d746dba3aa53cc49a171ca71ef527e2e3354c15cb8503080a3c082',
    'audit/host_q.csv': '43f96116fe27e220125f48aca704ee5cda806f445ca277ee962060aec35d67ed',
    'audit/quarter.csv': '3c17e9e94f5a7b89d020ec96227145e5da40832986cc64832190ddcd313e1a07',
    'tests/raw_host_check.csv': '741a315715ab8b899bef998cb18a89c7566d45428076b252e6aa2d2b70793c35',
    'results/runs.csv': 'eac34ac0b1608f12dc951585e96db5ef80c13905b29b280f2d4a81821ae89a4a',
    'results/host_contrasts.csv': 'f8a5b23ed5fa50a379798c6726ad453dd56b7a56ffab3014106f86d1e1f56525',
}


def read(p):
    with p.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f, strict=True))


def index(records, *keys):
    result = {tuple(row[k] for k in keys): row for row in records}
    assert len(records) == len(result), keys
    return result


def save(p, rows):
    p.parent.mkdir(exist_ok=True, parents=True)
    with p.open('x', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, rows[0].keys(), lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def wavg(v, us):
    return sum(x * t for x, t in zip(v, us, strict=True)) / sum(us)


def reconstruct(base):
    for file, h in PIN.items():
        assert sha(base / file) == h, file
    prior = index(read(base / 'audit/prior_runs.csv'), 'run_id')
    runs = index(read(base / 'results/runs.csv'), 'run_id')
    quarters = index(read(base / 'audit/quarter.csv'), 'run_id', 'i')
    hosts = index(read(base / 'audit/host_q.csv'), 'run_id', 'host_alias', 'i')
    checks = index(read(base / 'tests/raw_host_check.csv'), 'run_id', 'host', 'i')
    assert runs.keys() == prior.keys() and len(runs) == 46
    assert set(hosts) == set(checks)
    seen = set()
    seen_q = set()
    diff = defaultdict(D)
    nstatus = Counter()
    members = []
    sd08 = {}
    for (job,), run in sorted(runs.items()):
        p = prior[job,]
        cfg = run['configuration']
        m = int(run['m'])
        assert cfg == p['configuration'] and run['terminal'] == p['state']
        assert int(p['job_nodes']) == m == int(cfg.split('-')[1])
        codes = sorted(set(run['hosts'].split('|')))
        assert len(codes) == m
        count = int(p['job_q'])
        assert int(run['qual_q']) == count and int(p['host_q']) == m * count
        us = []
        timeline = []
        for i in range(count + 1):
            q = quarters[job, str(i)]
            seen_q.add((job, str(i)))
            t = int(q['GC_proxy_us'])
            nominal = int(q['nominal_us'])
            assert int(q['nodes']) == m and q['state'] == run['terminal']
            assert int(q['start_us']) == i * 900000000 and 0 < t <= nominal <= 900000000
            if i < count:
                assert nominal == 900000000 and t >= 855000000 and q['status'] == 'candidate'
            else:
                assert nominal < 900000000 and q['status'] == 'short_tail'
            assert re.fullmatch('[0-9a-f]{64}', q['mask_sha256'])
            assert not q['N_W'] and int(q['matched_meter_nodes']) == 0
            us.append(t)
            g = cp = D(0)
            for code in codes:
                key = job, code, str(i)
                h, c = hosts[key], checks[key]
                assert h['status'] == q['status'] and c['mask_identical'] == 'True'
                assert int(h['GC_proxy_us']) == t == int(c['valid_us'])
                seen.add(key)
                nstatus[h['status']] += 1
                for k in ['delta_G_W', 'delta_Cp_W']:
                    diff['archived_' + k] = max(diff['archived_' + k], abs(D(c[k])))
                g += D(h['G_W'])
                cp += D(h['C_proxy_W'])
            timeline.append((g / m, cp / m, t))
            for k, val in [('G_W_per_node', g / m), ('C_proxy_W_per_node', cp / m)]:
                diff['quarter_' + k] = max(diff['quarter_' + k], abs(val - D(q[k])))
        assert D(p['q_common_s']) * 10**6 == sum(us[:-1])
        assert D(p['all_observed_valid_s']) * 10**6 == D(run['valid_s']) * 10**6 == sum(us)
        if cfg == 'SD-08':
            sd08[job] = timeline
        part = []
        for code in codes:
            seq = [hosts[job, code, str(i)] for i in range(len(us))]
            g, cp = (wavg([D(h[k]) for h in seq], us) for k in ('G_W', 'C_proxy_W'))
            part.append(dict(configuration=cfg, job=job, host=code, terminal=run['terminal'],
                             full_windows=count, tail_valid_us=us[-1], valid_us=sum(us),
                             G_W=g, Cp_W=cp, K_W=g+cp))
        members.extend(part)
        for k in ('G', 'Cp', 'K'):
            actual = sum(row[k+'_W'] for row in part) / m
            diff['run_' + k + '_W'] = max(diff['run_' + k + '_W'], abs(actual - D(run[k+'_W_per_node'])))
    assert seen == set(hosts) and seen_q == set(quarters)
    assert len(members) == 299 and len(sd08) == 5 and max(diff.values()) < D('1e-8')
    receipt = dict(sources=PIN, runs=len(runs), host_runs=len(members), windows=len(seen_q),
                   host_windows=len(seen), host_status=nstatus, archived_masks_matched=len(checks),
                   quarter_status=Counter(q['status'] for q in quarters.values()),
                   max_absolute_errors_W={k: str(v) for k,v in sorted(diff.items())},
                   sensor_streams_reread=False, signed_differences='B minus A')
    return members, sd08, receipt


def contrasts(members):
    for a, b in combinations(members, 2):
        if a['configuration'] != b['configuration'] or a['host'] == b['host']:
            continue
        c = WITHIN if a['job'] == b['job'] else ACROSS
        dg, dc = (b[k] - a[k] for k in ('G_W','Cp_W'))
        yield dict(contrast=c, configuration=a['configuration'], job_a=a['job'], job_b=b['job'],
                   host_a=a['host'], host_b=b['host'], delta_G_W=dg, delta_Cp_W=dc,
                   delta_K_W=dg+dc, abs_delta_K_W=abs(dg+dc), abs_delta_G_W=abs(dg),
                   abs_delta_Cp_W=abs(dc), valid_a_us=a['valid_us'], valid_b_us=b['valid_us'])


def styles():
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.font_manager import fontManager
    faces = {f.name for f in fontManager.ttflist}
    chinese = next((f for f in ('Microsoft YaHei','Noto Sans CJK SC','SimHei','PingFang SC') if f in faces), None)
    if not chinese:
        raise RuntimeError('A CJK font is required for graphics; use --tables-only for numeric work.')
    plt.rcParams.update({'font.family':chinese, 'axes.unicode_minus':False,
                         'text.color':'#1b3545', 'axes.labelcolor':'#1b3545',
                         'xtick.color':'#4b5a66', 'ytick.color':'#4b5a66',
                         'axes.edgecolor':'#cdd8df'})
    return plt


def observe(pairs, sd, cfgs, path):
    """Explore raw contrasts and the five trajectories, before tabulation."""
    plt = styles()
    fig, ax = plt.subplots(1, 2, figsize=(14, 5.5), width_ratios=(1.2, 1), layout='constrained')
    for c, color, label, off in [(WITHIN,'#007e7e','同作业异机',-.15), (ACROSS,'#c05422','同档跨作业异机',.15)]:
        for i, cfg in enumerate(cfgs):
            xs = [float(p['abs_delta_K_W']) for p in pairs if p['configuration']==cfg and p['contrast']==c]
            ys = [i + off + ((j * .61803398875) % 1 - .5)*.20 for j in range(len(xs))]
            ax[0].scatter(xs,ys,color=color,s=6,alpha=.30,edgecolors='none',label=label if i==0 else None)
    ax[0].set(yticks=range(len(cfgs)),yticklabels=cfgs,xlabel='|ΔK|（W）',title='全有效段配对分布 · 含短尾')
    ax[0].invert_yaxis()
    ax[0].legend(loc='upper right',markerscale=3)
    for job, seg in sd.items():
        ax[1].plot(range(1,len(seg)+1), [float(g+c) for g,c,t in seg], marker='o',label=job)
    ax[1].axvline(3.5,ls='--',color='#7f8c95')
    ax[1].set(xticks=range(1,6),xlabel='刻钟序号（末点为短尾）',ylabel='每台 K（W）',title='SD-08 · 五次有效时段')
    ax[1].legend(loc='lower left')
    fig.savefig(path, dpi=145)
    plt.close(fig)


def configs(members):
    return sorted({m['configuration'] for m in members}, key=lambda s:(not s.startswith('SD'),s))

def summarize(pairs, cfgs):
    summary, units = [], []
    for contrast in (WITHIN, ACROSS):
        for cfg in ['ALL', *cfgs]:
            part = [p for p in pairs if p['contrast']==contrast and cfg in ('ALL',p['configuration'])]
            run_ids = {p[k] for p in part for k in ('job_a','job_b')}
            subsets = defaultdict(list)
            for p in part:
                subsets[p['job_a'],p['job_b']].append(p['abs_delta_K_W'])
            mids = [median(v) for v in subsets.values()]
            if cfg != 'ALL':
                for (a,b), v in sorted(subsets.items()):
                    units.append(dict(contrast=contrast,configuration=cfg,job_a=a,job_b=b,
                                      pairs=len(v),median_abs_delta_K_W=median(v)))
            summary.append(dict(contrast=contrast,configuration=cfg,pairs=len(part),
                                unique_runs=len(run_ids),units=len(subsets),
                                median_abs_delta_K_W=median(p['abs_delta_K_W'] for p in part) if part else None,
                                median_of_unit_medians_W=median(mids) if mids else None,
                                median_abs_delta_G_W=median(p['abs_delta_G_W'] for p in part) if part else None,
                                median_abs_delta_Cp_W=median(p['abs_delta_Cp_W'] for p in part) if part else None))
    return summary, units


def first45(sd):
    for job, seg in sorted(sd.items()):
        assert len(seg) >= 4
        us = [t for g,c,t in seg]
        g, cp = [wavg([row[k] for row in seg],us) for k in (0,1)]
        fg, fc = [wavg([row[k] for row in seg[:3]],us[:3]) for k in (0,1)]
        q = [g+c for g,c,t in seg]
        kj = sum(x * t for x, t in zip(q,us))
        yield dict(job=job,valid_min=D(sum(us))/60000000,G_W=g,Cp_W=cp,K_W=g+cp,
                   known_8_kWh=kj*8/D('3.6e12'),first45_G_W=fg,first45_Cp_W=fc,first45_K_W=fg+fc,
                   q1_W=q[0],q2_W=q[1],q3_W=q[2],q4_W=q[3] if len(q)>4 else None,q4_status='short_tail' if len(q)==4 else 'candidate',
                   first45_valid_us=sum(us[:3]),full_quarters=len(seg)-1,tail_valid_us=us[-1],
                   tail_K_W=q[-1],total_valid_us=sum(us),first45_known_8_kWh=(fg+fc)*sum(us[:3])*8/D('3.6e12'))


def verify_cross(base, pairs, members, summary, receipt):
    old = index([p for p in read(base/'results/host_contrasts.csv') if p['contrast']==ACROSS],
                'a','b','code_a','code_b')
    new = index([p for p in pairs if p['contrast']==ACROSS],'job_a','job_b','host_a','host_b')
    assert old.keys() == new.keys()
    assert all(v['cfg_a']==v['cfg_b']==new[k]['configuration'] for k,v in old.items())
    e = max(abs(D(v['delta_'+s]) - new[k]['delta_'+s+'_W']) for k,v in old.items() for s in ('G','Cp','K'))
    assert e < D('1e-16')
    hosts = defaultdict(set)
    by_config = defaultdict(list)
    for m in members:
        hosts[m['job']].add(m['host'])
        if m['job'] not in by_config[m['configuration']]:
            by_config[m['configuration']].append(m['job'])
    within = Counter()
    across = Counter()
    same = Counter()
    for cfg, jobs in by_config.items():
        within[cfg] = sum(len(hosts[j])*(len(hosts[j])-1)//2 for j in jobs)
        for a,b in combinations(jobs,2):
            same[cfg] += len(hosts[a]&hosts[b])
            across[cfg] += len(hosts[a])*len(hosts[b])-len(hosts[a]&hosts[b])
    for row in summary:
        tab = within if row['contrast']==WITHIN else across
        assert row['pairs']==(sum(tab.values()) if row['configuration']=='ALL' else tab[row['configuration']])
    receipt.update(same_codes_removed=dict(same),excluded_cross_same_code=sum(same.values()),
                   verified_prior_cross_pairs=len(old), max_prior_cross_delta_error_W=str(e),
                   same_run_pairs=sum(within.values()), cross_run_pairs=sum(across.values()))

def compare_review(review, summary, sd08, receipt):
    # Reference files are not consulted by the numerical or drawing paths.
    matches = [s for s in read(review/'matched_contrasts.csv') if s['contrast'] in (WITHIN,ACROSS)]
    by_key = index(matches,'contrast','config_a')
    assert set(by_key)=={(s['contrast'],s['configuration']) for s in summary if s['pairs']}
    diff = D(0)
    for s in summary:
        if s['pairs']==0:
            continue
        ref = by_key[s['contrast'],s['configuration']]
        assert s['configuration']==ref['config_b']
        for col, refcol in [('pairs','host_pairs'),('units','unique_job_pairs_or_jobs'),('unique_runs','unique_jobs')]:
            assert s[col]==int(ref[refcol])
        diff = max(diff, abs(s['median_abs_delta_K_W']-D(ref['median_abs_delta_K_W'])),
                   abs(s['median_of_unit_medians_W']-D(ref['median_of_pair_medians_W'])))
    ref_rows = index(read(review/'sd08.csv'),'job')
    assert set(ref_rows)==set(index(sd08,'job'))
    deltas = defaultdict(D)
    cells = blanks = 0
    for job in sd08:
        for k,v in ref_rows[job['job'],].items():
            if k == 'job':
                continue
            if not v:
                assert job[k] is None
                blanks += 1
            else:
                cells += 1
                deltas[k] = max(deltas[k], abs(job[k]-D(v)))
    assert diff <= D('0.005001') and max(deltas.values()) < D('1e-8')
    receipt.update(reference_checks=dict(hashes={f:sha(review/f) for f in ('matched_contrasts.csv','sd08.csv')},
                                         comparison_rows=len(by_key),max_absolute_difference_W=str(diff),
                                         sd08_numeric_cells=cells,sd08_blank_matches=blanks,
                                         sd08_max_absolute_difference={k:str(v) for k,v in sorted(deltas.items())}))


def chart(summary,cfgs,path):
    plt = styles()
    fig = plt.figure(figsize=(14,8.2))
    fig.text(.045,.935,'同作业内的主机差异较小，SD-08 与 SD-16 的差异主要出现在作业之间',
             fontsize=20, weight='bold')
    fig.text(.045,.880,'按共同有效微秒计算各台已知分项 K = GPU 板功率 + CPU 代理，比较两台主机均值之差的绝对值。',
             fontsize=12, color='#446175')
    rows = ['ALL',*cfgs]
    colors = ['#037777','#aa4b17']
    for j,(contrast, label, color) in enumerate(zip((WITHIN,ACROSS), ('同次作业 · 不同主机代码','同档跨作业 · 不同主机代码'),colors)):
        origin=.045+j*.467
        fig.text(origin,.805, label, weight='bold', color=color, fontsize=15)
        fig.text(origin+.066,.757,'机对数',ha='left', fontsize=11)
        fig.text(origin+.219,.757,'功率绝对差中位数（W）',ha='center', fontsize=11)
        fig.text(origin+.375,.757,'逐对',ha='right', fontsize=11)
        fig.text(origin+.436,.757,'等权',ha='right', fontsize=11)
        bg=fig.add_axes([origin-.004,.195,.447,.544])
        bg.axis('off')
        bg.set_ylim(9.5,-.5)
        ax=fig.add_axes([origin+.126,.195,.194,.544],facecolor='none')
        ax.set_xscale('log')
        ax.set_xlim(4,450)
        ax.set_ylim(9.5,-.5)
        ax.set_xticks([5,10,20,50,100,200,400],['5','10','20','50','100','200','400'])
        ax.minorticks_off()
        ax.set_yticks([])
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, pad=7)
        ax.grid(axis='x',color='#dbe4e9',lw=.8,zorder=0)
        for i,cfg in enumerate(rows):
            emphasis = cfg in ('SD-08','SD-16','ALL')
            weight = 'bold' if emphasis else 'normal'
            s, = [s for s in summary if s['configuration']==cfg and s['contrast']==contrast]
            shade = '#dce8ed' if cfg=='ALL' else ('#fdf1df' if emphasis else ('#f3f7f8' if i%2==0 else '#ffffff'))
            bg.axhspan(i-.48,i+.48,color=shade,ec='none')
            def write(dx, t, ha='right', txt_color='#173448'):
                bg.text(.01+dx/.447,i,t,weight=weight,fontsize=11.5,ha=ha,va='center',color=txt_color)
            write(0,'全部' if cfg=='ALL' else cfg,'left')
            write(.095,f"{s['pairs']:,}")
            if not s['pairs']:
                ax.text(42,i,'单机作业，无机对',fontsize=11,ha='center',va='center',
                        color='#6a7e89',bbox=dict(facecolor='white',edgecolor='none',pad=1))
                write(.374,'—')
                write(.435,'—')
                continue
            v,w = s['median_abs_delta_K_W'], s['median_of_unit_medians_W']
            write(.374,f'{v:.2f}',txt_color=color)
            write(.435,f'{w:.2f}')
            ax.plot([float(v),float(w)],[i-.115,i+.115],lw=1.3,color='#869ca2',zorder=2)
            ax.scatter(float(v),i-.115,s=54,marker='o',color=color,linewidths=.7,edgecolors='white',zorder=3)
            ax.scatter(float(w),i+.115,s=34,marker='D',edgecolors='#233f4c',facecolors='white',linewidths=1.3,zorder=3)
    fig.text(.045,.093,'实心圆表示逐机对中位数，空心菱形表示各作业或作业对先取中位数、再等权取中位数。横轴为对数刻度。',fontsize=11)
    fig.text(.045,.047,'左图含 41 次多机作业，右图含 46 次作业形成的 96 个同档作业对。主机对重复使用作业，不能作为独立试验。',color='#4c6470',fontsize=11)
    fig.savefig(path,dpi=160)
    plt.close(fig)


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument('--base',required=True,type=Path)
    p.add_argument('--review',type=Path,help='Optional independent comparison, after calculations')
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--tables-only',action='store_true',help='Python standard library only')
    args = p.parse_args()
    d = args.out.resolve()
    if not __debug__ or d.is_relative_to(args.base.resolve()) or (args.review and d.is_relative_to(args.review.resolve())):
        p.error('use assertions and a separate output directory')
    members, sd, receipt = reconstruct(args.base)
    pairs = list(contrasts(members))
    cfgs = configs(members)
    d.mkdir(parents=True,exist_ok=False)
    if not args.tables_only:
        (d/'figures').mkdir()
        observe(pairs, sd, cfgs, d/'figures/host_observation.png')
    summary,units = summarize(pairs,cfgs)
    verify_cross(args.base,pairs,members,summary,receipt)
    sd08 = list(first45(sd))
    if not args.tables_only:
        chart(summary,cfgs,d/'figures/host_contrasts.png')
    if args.review:
        compare_review(args.review,summary,sd08,receipt)
    for name,data in [('host_pairs',pairs),('host_means',members),('host_summary',summary),('host_units',units),('sd08',sd08)]:
        save(d/'results'/(name+'.csv'),data)
    (d/'tests').mkdir()
    receipt['status']='PASS'
    (d/'tests/hosts.json').write_bytes((json.dumps(receipt,indent=2)+'\n').encode())
    print('OK',len(members),'members,',len(pairs),'pairs,',len(units),'units,',len(sd08),'SD-08 jobs')


if __name__=='__main__':
    main()
