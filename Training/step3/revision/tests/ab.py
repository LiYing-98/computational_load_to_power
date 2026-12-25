"""R06 independent audit. Reads revision tables and immutable upstream evidence.
Recompute using disjoint-interval sums, raw trapezoids and counterfactual B inputs.
No import of the revision study program. Only output is audit/check_ab.csv.
"""
from __future__ import annotations
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[key]='1'
import sys,csv,math,argparse
from pathlib import Path
import pandas as pd
import numpy as np

def parse():
    p=argparse.ArgumentParser()
    p.add_argument('--repo',type=Path,default=Path('../../..'))
    p.add_argument('--out',type=Path,default=Path('.'))
    return p.parse_args()
def maxabs(x):
    x=np.asarray(x,float)
    return np.max(abs(x)) if x.size else 0.
class Check:
    def __init__(self,repo,out):
        self.out=out;self.repo=repo
        self.step=repo/'Training/step3/results';self.rev=out/'results'
        self.records=[]
    def add(self,key,title,basis,actual,target=0,unit='项',tol=0,ev='results/windows.csv'):
        delta=float(actual)-float(target)
        self.records.append(dict(test_id=f'AB{len(self.records)+1:03}',task='R06',object_key=key,check=title,
           basis=basis,recomputed=actual,expected=target,units=unit,tolerance=tol,delta=delta,
           status='PASS' if abs(delta)<=tol else 'FAIL',evidence=ev))
    def tables(self):
        w=pd.read_csv(self.rev/'windows.csv',low_memory=False)
        sc=pd.read_csv(self.rev/'scores.csv')
        branches=pd.read_csv(self.rev/'branches.csv')
        old=pd.read_csv(self.step/'windows.csv',low_memory=False).rename(columns={'bin_start_s':'start_s'})
        keys=['run_id','domain','protocol','method','scale_s','origin_s','start_s']
        self.add('窗口','重复键','时间、域、方法、协议',w.duplicated(keys).sum())
        z=old.merge(w,on=keys,how='left',suffixes=('_old',''),validate='1:1')
        self.add('原逐箱','历史复算行数','逐行按键核重建量',z.candidate_W.notna().sum(),len(old))
        for nm,vals,unit,tol in [('实测',z.actual_W_old-z.actual_W,'W',2e-6),
                   ('同掩码',z.valid_s_old-z.valid_s,'s',2e-6),
                   ('右端点',z.bin_end_s-z.end_s,'s',2e-6),
                   ('曲线',z.reconstructed_W-z.candidate_W,'W',2e-6),
                   ('每箱电差',1000*(z.reconstructed_kWh-z.actual_kWh)-z.delta_Wh,'Wh',2e-6)]:
            self.add('原逐箱',nm,'历史约12位有效数字，叠加重新积分的舍入差',maxabs(vals),0,unit,tol)
        del z,old
        p=pd.read_csv(self.step/'parameters.csv')
        v=branches[branches.method!='M1_active']
        matched=p.merge(v,on=['run_id','protocol','method'],suffixes=('_old',''),validate='1:1',how='left')
        self.add('全部参数','历史分支与可行性不符数','按参数键回查',(matched.feasible!=matched.feasible_old).sum(),ev='results/branches.csv')
        b4=matched[(matched.method=='M4')&(matched.protocol=='B')&matched.feasible]
        actual=np.where(b4.first_W.notna(),'末段延续',np.where(b4.outer_s.notna(),'外周期顺推','退回主体'))
        self.add('M4','前半实际分支分类差','先查 first_W 再查 outer_s 与段数',(b4.actual_branch!=actual).sum(),ev='results/branches.csv')
        for name,n in [('末段延续',35),('退回主体',28),('外周期顺推',0)]:
            self.add('M4',name,'历史候核数与独立按字段重建',sum(actual==name),n,'作业',ev='results/branches.csv')
        b=w[(w.protocol=='B')&w.candidate_W.notna()]
        for m in ['M1','M4']:
            zz=b[b.method==m].merge(p[(p.method==m)&(p.protocol=='B')][['run_id','base_W']],on='run_id',validate='m:1')
            self.add(m,'后半常值偏离最大值','对照历史参数 base_W，含无谷与末段延续',maxabs(zz.candidate_W-zz.base_W),0,'W',1e-5)
        self.add('B','切点前或跨切点判入评分','与完整观测跨度二分对照',
            sum(b.start_s < b.run_id.map(branches.drop_duplicates('run_id').set_index('run_id').span_s)/2-1e-6))
        self.add('单箱','非法振幅或变化率','单箱只定义水平',sc[sc.bins==1][['obs_swing_W','est_swing_W','swing_ratio']].notna().sum().sum(),ev='results/scores.csv')
        self.add('小分母','非法变化率','实测振幅小于等于1e-5 W',sc[sc.obs_swing_W<=1e-5].swing_ratio.notna().sum(),ev='results/scores.csv')
        eligible=w[w.used.notna()].copy()
        eligible['scope']=eligible.used.str.split('|',regex=False)
        eligible=eligible.explode('scope')
        keys=['run_id','protocol','method','scale_s','scope']
        rs=eligible.assign(ae=eligible.delta_Wh.abs()).groupby(keys).agg(
            n=('start_s','size'),t=('valid_s','sum'),e=('delta_Wh','sum'),a=('ae','sum'),
            p=('actual_W','max'),q=('actual_W','min'),u=('candidate_W','max'),v=('candidate_W','min'))
        z=sc.merge(rs,on=keys,validate='1:1',how='outer')
        self.add('全部评分','无同窗结果数','按逐箱 used 的不同切片分开复核',z.n.isna().sum()+z.bins.isna().sum())
        for title,diff,unit,tol in [('分母',z.n-z.bins,'箱',0),('覆盖',z.t-z.valid_s,'s',1e-6),
                 ('MAE',z.a*3600/z.t-z.mae_W,'W',2e-6),('有符号',z.e/1000-z.signed_kWh,'kWh',1e-7),
                 ('绝对和',z.a/1000-z.abs_kWh,'kWh',1e-7),('实测幅差',(z.p-z.q-z.obs_swing_W)[z.n>1],'W',2e-6),
                 ('估计幅差',(z.u-z.v-z.est_swing_W)[z.n>1],'W',2e-6)]:
            self.add('全部评分',title,'按逐箱功率与有效秒重算',maxabs(diff),0,unit,tol)
        del eligible,rs,z
        old=pd.read_csv(self.step/'paired_summary.csv')
        old=old[(old.layer=='all')&(old.group=='all')].rename(columns={'scenario':'scope'})
        pairs=pd.read_csv(self.rev/'ab/pairs.csv')
        pairs=pairs[(pairs.task=='ALL')&(pairs.cards=='ALL')]
        z=old.merge(pairs,on=['source','protocol','method','scope','scale_s'],validate='1:1',how='left',suffixes=('_old',''))
        for lhs,rhs in [('runs','common'),('bins_old','bins'),('improve_med','M0_med_W'),('median_vs_M1','M1_med_W'),
                        ('better','M0_better'),('tie','M0_tie'),('worse','M0_worse')]:
            unit='W' if rhs.endswith('_W') else '个'
            self.add('历史作业配对',lhs,'独立按来源、同窗复核',maxabs(z[lhs]-z[rhs]),0,unit,2e-6 if unit=='W' else 0,'results/ab/pairs.csv')
        v=pd.read_csv(self.step/'sim_windows.csv')
        v['protocol']=v.support_id.str.split('-').str[1]
        v['scale_s']=v.support_id.str.split('-').str[-1].astype(int)
        keys=['run_id','protocol','scale_s','start_s']
        s=v.groupby(keys).reconstructed_W.agg(['size','mean']).reset_index()
        s=s.merge(w[(w.method=='M3')&(w.origin_s==0)],how='left',on=keys,validate='1:1')
        self.add('M3','每窗实现条数差','上游逐窗种子复算',maxabs(s['size']-20))
        self.add('M3','曲线先平均最大差','先同箱平均20次',maxabs(s['mean']-s.candidate_W),0,'W',2e-6)
        d=pd.read_csv(self.rev/'ab/draws.csv')
        z=pd.read_csv(self.step/'sim_scores.csv').rename(columns={'support_id':'support'})
        y=z.merge(d,on=['support','seed'],how='left',validate='1:1')
        self.add('M3','每次实现与原单次评分配对','原支持及抽样种子',y.mae_W.notna().sum(),len(z),'次',ev='results/ab/draws.csv')
        self.add('M3','单次最大差','按种子逐条复核',maxabs(y.error_mae_W-y.mae_W),0,'W',2e-6,'results/ab/draws.csv')
        self.m1(p,w)

    def m1(self,p,w):
        t=pd.read_csv(self.step/'support.csv')
        t={k:(q.start_s.to_numpy(),q.end_s.to_numpy()) for k,q in t.groupby('run_id')}
        pars=p[(p.method=='M1')&(p.protocol=='A')].set_index('run_id')
        errs=[];resid=[];dactive=[];dw=[]
        x=w[(w.protocol=='A')&(w.scale_s==60)&(w.origin_s==0)&(w.method=='M1_active')&w.candidate_W.notna()]
        m=pd.read_csv(self.rev/'ab/m1.csv')
        for key,sub in x.groupby('run_id'):
            l,h=t[key];a=pars.loc[key]
            v=lambda left,right:sum((min(r,right)-max(s,left)) for s,r in zip(l,h) if min(r,right)>max(s,left))
            gap1=a.head_s-v(0,a.head_s);gap2=a.tail_s-v(a.end_s-a.tail_s,a.end_s)
            bias=((a.base_W-a.head_W)*gap1+(a.base_W-a.tail_W)*gap2)/3600
            orig=m[(m.run_id==key)&(m.scope=='whole')].iloc[0]
            resid.append(bias-orig.wall_error_Wh)
            errs.append(sum(sub.delta_Wh))
            # Invert cumulative-valid endpoints on disjoint observed intervals.
            def endpoint(length,l,h,upper):
                if length<=0:return 0.
                for start,end in zip(l,h):
                    if length<=end-start+1e-7:return start+length
                    length-=end-start
                return upper
            end=a.end_s
            left=endpoint(a.head_s,l,h,end)
            right=end-endpoint(a.tail_s,end-h[::-1],end-l[::-1],end)
            for row in sub.itertuples():
                j=row.valid_s*a.base_W
                if row.start_s<left:
                    j+=v(row.start_s,min(row.end_s,left))*(a.head_W-a.base_W)
                if row.end_s>right:
                    j+=v(max(row.start_s,right),row.end_s)*(a.tail_W-a.base_W)
                dactive.append((j-row.candidate_W*row.valid_s)/3600)
            dw.append((orig.actual_kWh-np.dot(sub.valid_s,sub.actual_W)/3.6e6)*1000)
        for name,vals in [('闭合偏差',errs),('原残差解析式',resid),('独立累计时间反算每分钟',dactive),('实测电量可加',dw)]:
            self.add('M1',name,'从有效区间反算端点，逐分钟有效时长积分，允许历史列舍入',maxabs(vals),0,'Wh',1e-5,'results/ab/m1.csv')

    def harmonic(self):
        source='results/ab/mechanism.csv'
        rows=pd.read_csv(self.out/source)
        k='N10742981'
        supp=pd.read_csv(self.step/'support.csv')
        supp=supp[supp.run_id==k]
        pars=pd.read_csv(self.step/'parameters.csv')
        p=pars[(pars.protocol=='B')&(pars.run_id==k)&(pars.method=='M2')].iloc[0]
        groups=pd.read_csv(self.step/'groups.csv')
        groups=groups[(groups.run_id==k)&(groups.n>=2)&(groups.limit_s==60)]
        errors=[]
        for r in rows.itertuples():
            lo=supp.start_s.clip(r.start_s,r.end_s).to_numpy()
            hi=supp.end_s.clip(r.start_s,r.end_s).to_numpy()
            use=lo<hi
            lo,hi=lo[use],hi[use]
            dense=sum(np.sum(hi.clip(a.start_s,a.end_s)-lo.clip(a.start_s,a.end_s)) for a in groups.itertuples())
            errors.append([r.valid_s-sum(hi-lo),dense-r.dense_s])
            # Enumerate high intervals explicitly, no periodic primitive.
            for T,expected,expected_all in [(p.T_s,r.fixed_W,r.no_gap_W),(20.,r.harmonic_W,r.harmonic_full_W)]:
                n0=math.floor((r.start_s-p.phi_s)/T)
                n1=math.ceil((r.end_s-p.phi_s)/T)
                start=np.arange(n0,n1+1)*T+p.phi_s
                end=start+p.D*T
                high_full=sum(end.clip(r.start_s,r.end_s)-start.clip(r.start_s,r.end_s))
                high=sum(sum(end.clip(l,h)-start.clip(l,h)) for l,h in zip(lo,hi))
                factor=p.PH_W-p.PL_W
                errors[-1].extend([p.PL_W+factor*high/sum(hi-lo)-expected,p.PL_W+factor*high_full/r.scale_s-expected_all])
            reconstruction=dense*r.local_dense_W if dense>1e-7 else 0.
            if r.valid_s-dense>1e-7:reconstruction+=(r.valid_s-dense)*r.local_outside_W
            errors[-1].append(reconstruction/r.valid_s-r.actual_W)
        a=np.array(errors)
        for name,delta,unit in [('同掩码及组间覆盖',a[:,:2],'s'),('原方波与整除方波',a[:,2:6],'W'),('两类时段箱均值回代',a[:,6],'W')]:
            self.add(k,name,'显式枚举各周期高台与历史有效区间交集，45+3 箱分别验算',maxabs(delta),0,unit,1e-5,source)
        self.add(k,'实际分钟与刻钟支持','按箱长计数',sum(rows.scale_s==60),15*sum(rows.scale_s==900),'箱',0,source)
        self.add(k,'谐波对照连续均值极差','完整周期数学恒等式',rows.harmonic_full_W.max()-rows.harmonic_full_W.min(),0,'W',1e-6,source)

    def raw(self):
        sys.path.insert(0,str(self.repo/'Training/step3/src'))
        import traces as tr
        import curves as cv
        records=tr.catalogue(self.repo)
        intervals=pd.read_csv(self.rev/'ab/intervals.csv')
        m=intervals[(intervals.method=='M0')&(intervals.protocol=='A')&(intervals.scope=='whole')].set_index('run_id')
        support=pd.read_csv(self.step/'support.csv')
        targets=['N10742981','X04_083','N10742994','X04_009','X04_005','N10742795','X04_010']
        def train_prefix(rec,streams,cut,times,horizon):
            pre=tr.Trace(rec,streams,cut)
            params=[]
            r=tr.getlow(pre,'main')
            models=cv.fit(pre,r,tr.packs(pre,r),lambda k,**v:params.append((k,repr(v))))
            points={}
            for name,curve in models.items():
                if name=='M3':
                    _,pp,chain,seed=curve.F
                    fs=[cv.drawn(chain,pp,seed+i,horizon)[0] for i in range(20)]
                else:fs=[curve.F]
                points[name]=np.asarray([(f(times+0.5)-f(times))/.5 for f in fs])
            return params,points
        for rec in records:
            k=rec['run_id']
            if k not in targets:continue
            z=tr.rawdata(rec,self.repo)
            n=sum(g for t,v,g in z)
            run=m.loc[k]
            # Direct raw single-card trapezoids over immutable valid intervals.
            use=support[support.run_id==k]
            J=[]
            for tt,power,g in z:
                if not g:continue
                for v in power.T:
                    integral=np.r_[0,np.cumsum(np.diff(tt)*(v[1:]+v[:-1])/2)]
                    def energy(x):
                        j=np.clip(np.searchsorted(tt,x)-1,0,len(tt)-2)
                        return integral[j]+(x-tt[j])*(np.interp(x,tt,v)+v[j])/2
                    J.append(sum(energy(use.end_s.to_numpy())-energy(use.start_s.to_numpy())))
            self.add(k,'整组与四卡','逐卡原始点梯形积分与逐窗四卡平均电量乘节点数',math.fsum(J)/3.6e6,n*run.actual_kWh,'kWh',1e-7,'results/ab/intervals.csv')
            self.add(k,'均摊','逐卡电量有效秒反算',math.fsum(J)/run.valid_s/(4*n),run.actual_W/4,'W',1e-5,'results/ab/intervals.csv')
            end=min(t[-1] for t,v,g in z);cut=end/2
            times=np.linspace(cut+1,end-1,137)
            a,yy=train_prefix(rec,z,cut,times,end)
            z2=[]
            for t,v,g in z:
                w=v.copy()
                w[t>cut]=(v[t>cut]*.04+9 if g else -v[t>cut])
                z2.append((t,w,g))
            modified=rec|{'mean':-1,'valid':-1,'span':-1}
            if 'curve' in modified:modified['curve']=None
            b,zz=train_prefix(modified,z2,cut,times,end+3600)
            self.add(k,'B 锁参不变','全部后半功率替换，隐藏原摘要和完整数组',int(a!=b or yy.keys()!=zz.keys()),ev='results/branches.csv')
            self.add(k,'B 同时刻锁定输出不变','另改后半掩码条件，延长生成区间，137 个半秒积分及所有 M3 路径',
                max(maxabs(yy[k0]-zz[k0]) for k0 in yy),0,'W',1e-6,'results/branches.csv')
            # Restrict scoring masks only, never pass measured suffix to generation.
            for mask in (times<cut+(end-cut)*.8,np.arange(len(times))%3!=0):
                for name in yy:assert np.allclose(yy[name][:,mask],zz[name][:,mask],rtol=0,atol=1e-6)
        for base in [100.,600.]:
            t=np.arange(421,dtype=float)
            z=[(t,np.full((len(t),4),base),True)]
            rec={'source':'S01','run_id':'synthetic'}
            x=tr.Trace(rec,z,210.)
            rule=tr.getlow(x,'main');data=[]
            f=cv.fit(x,rule,tr.packs(x,rule),lambda k,**v:data.append(v))
            p=next(v for v in data if v['method']=='M1')
            self.add('合成210秒前段','全低无主体' if base==100 else '无谷',
                '仅测试边界，低段等于前段全长时退回前半均值',p['base_W'],4*base,'W',1e-7,'tests/ab.py')
            self.add('合成210秒前段','无顺推谷形','后半新起点处锁定值',f['M1'].F(221.)-f['M1'].F(220.),4*base,'W',1e-7,'tests/ab.py')
    def save(self):
        a=pd.DataFrame(self.records)
        (self.out/'audit').mkdir(exist_ok=True,parents=True)
        a.to_csv(self.out/'audit/check_ab.csv',encoding='utf-8-sig',float_format='%.13g',index=False,lineterminator='\n')
        bad=a[a.status!='PASS']
        print('R06 tests',len(a),'failures',len(bad))
        if len(bad):print(bad.to_string(index=False));raise SystemExit(1)
if __name__=='__main__':
    args=parse()
    obj=Check(args.repo,args.out)
    obj.tables()
    obj.raw()
    obj.harmonic()
    obj.save()
