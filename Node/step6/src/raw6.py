"""Independent ORFEO raw check for the diagnostic branch. No network or upstream execution."""
from pathlib import Path
if __package__:
    from .handoff6 import Inputs,S,as_sec,digest,equal,near,read,require,unique,write
else:
    from handoff6 import Inputs,S,as_sec,digest,equal,near,read,require,unique,write


def sparse_tracks(a,receipts,refs,raw):
    """Read only checked local CPU byte ranges. Never contact an external endpoint."""
    import io,re
    import numpy as np
    import pandas as pd
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    def checked(k):
        path=(S/k).resolve()
        require(path.is_relative_to(S.parent),k)
        rec=receipts[k]
        equal(digest(path),rec['sha256'],k)
        a.sources.append(dict(path=path.relative_to(S.parents[1]).as_posix(),
                              key='host+timestamp+sensor/index/package',
                              use='ORFEO 2026-03-02 原始信号复核与严格负差占时，X',
                              enters_prediction=False,sha256=rec['sha256']))
        return path
    class Sparse(io.RawIOBase):
        def __init__(self):
            self.pos=0
            self.blocks=[(0,b'PAR1')]
            lengths=set()
            for k in refs:
                rec=receipts[k]
                part=checked(k).read_bytes()
                if rec['range']:
                    start,end,size=map(int,re.findall(r'\d+',rec['range']))
                    lengths.add(size)
                else:
                    start,end=int(rec['begin']),int(rec['end'])
                equal(len(part),end-start+1,k)
                self.blocks.append((start,part))
            equal(len(lengths),1,'turbostat 文件总长')
            self.length=lengths.pop()

        def tell(self):
            return self.pos

        def readable(self):
            return True

        def seekable(self):
            return True

        def seek(self,n,whence=0):
            self.pos=(0,self.pos,self.length)[whence]+n
            return self.pos

        def read(self,n=-1):
            if n<0:
                n=self.length-self.pos
            for off,part in self.blocks:
                i=self.pos-off
                if 0<=i<=len(part)-n:
                    self.pos+=n
                    return part[i:i+n]
            raise ValueError('原始字节不完整')

    hosts=['dgx003','dgx004','dgx005','gpu001','gpu002','gpu003','gpu004']
    fq=[h+'.hpc.rd.areasciencepark.it'for h in hosts]
    date=pd.Timestamp('2026-03-02T00:00:00Z')
    def select(file,columns,groups=None):
        parts=[]
        for b in file.iter_batches(batch_size=500000,columns=columns,row_groups=groups,use_threads=False):
            ok=pc.is_in(b['host'],value_set=pa.array(fq))
            if 'package' in columns:
                ok=pc.and_(ok,pc.and_(pc.is_in(b['package'],value_set=pa.array(['0','1'])),pc.is_valid(b['package_power_watt'])))
            if 'name' in columns:
                ok=pc.and_(ok,pc.equal(b['name'],'System_Board_Pwr_Consumption'))
            if pc.any(ok).as_py():
                parts.append(b.filter(ok).to_pandas())
        df=pd.concat(parts,ignore_index=True)
        return df.loc[(df.timestamp>=date)&(df.timestamp<date+pd.Timedelta(days=1))]
    cpu=Sparse()
    reader=pq.ParquetFile(cpu,pre_buffer=False)
    groups=[]
    for i in range(reader.num_row_groups):
        t=reader.metadata.row_group(i).column(0).statistics
        if any((t.max-date).total_seconds()>=s-2 and (t.min-date).total_seconds()<s+902 for s in range(0,86400,10800)):
            groups.append(i)
    c=select(reader,['timestamp','host','package','package_power_watt'],groups)
    del reader,cpu
    n=select(pq.ParquetFile(checked(raw[0])),['timestamp','host','name','unit','value'])
    require((n.unit=='W').all(),'IPMI 原始单位')
    g=select(pq.ParquetFile(checked(raw[1])),['timestamp','host','index','power_draw'])
    def curve(frame,field):
        tab=frame.sort_values('timestamp')
        t=(tab.timestamp-date).dt.total_seconds().to_numpy()
        values=tab[field].to_numpy(dtype=float)
        require(np.all(np.diff(t)>0) and len(t)>1,field)
        return t,values
    for host,f in zip(hosts,fq):
        z=g[g.host==f]
        cards=8 if host.startswith('dgx') else 2
        equal(set(map(int,z['index'].unique())),set(range(cards)),host)
        require(not z.duplicated(['timestamp','index']).any(),host)
        counts=z.groupby('timestamp').power_draw.agg(['sum','count']).reset_index()
        require((counts['count']==cards).all(),host)
        tracks={'N':curve(n[n.host==f],'value'),'G':curve(counts,'sum')}
        for k in ('0','1'):
            tracks['C'+k]=curve(c[(c.host==f)&(c.package==k)],'package_power_watt')
        yield host,tracks


def negative_share(left,right):
    """Fraction of a line segment strictly below zero, excluding isolated roots."""
    import numpy as np
    share=np.zeros_like(left,dtype=float)
    share[(left<0)&(right<=0)]=1.
    share[(left==0)&(right<0)]=1.
    crossing=((left<0)&(right>0))|((left>0)&(right<0))
    share[crossing]=np.minimum(left[crossing],right[crossing])/(-np.abs(left[crossing]-right[crossing]))
    return share


def strict_occupancy(tracks_by_host,windows,checks,negative):
    """Intersect actual bracketing support, then solve crossings on native linear pieces."""
    import numpy as np
    lookup=unique(checks,'window_id')
    summary=[]
    raw_bins={(x['host'],x['mask'],int(as_sec(x['utc']))):x for x in negative}
    equal(len(raw_bins),len(negative),'负均值键')
    for h,tracks in tracks_by_host:
        for mask,names,label in [('NG',('N','G'),'B'),('NGC',('N','G','C0','C1'),'R')]:
            knots=np.unique(np.concatenate([np.arange(86401)]+[tracks[k][0] for k in names]))
            mid=(knots[1:]+knots[:-1])*.5
            good=(mid%10800<900) if mask=='NGC'else np.ones(len(mid),bool)
            cols={}
            for k in names:
                ts,watts=tracks[k]
                idx=np.searchsorted(ts,mid)
                good&=(idx>0)&(idx<len(ts))
                r=idx.clip(1,len(ts)-1)
                good&=(ts[r]-ts[r-1]<=2+1e-8)&np.isfinite(watts[r])&np.isfinite(watts[r-1])
                cols[k]=np.interp(knots,ts,watts)
            cols['B']=cols['N']-cols['G']
            if mask=='NGC':
                cols['C']=cols['C0']+cols['C1']
                cols['R']=cols['B']-cols['C']
            scale=sum(np.abs(cols[k]) for k in names)
            z=cols[label].copy()
            z[np.abs(z)<=32*np.finfo(float).eps*np.maximum(scale,1.)]=0
            left,right=z[:-1][good],z[1:][good]
            dt=np.diff(knots)[good]
            under=negative_share(left,right)*dt
            require(np.all((under>=0)&(under<=dt)),h)
            for width in (1,60,900):
                index=(mid[good]//width).astype(int)
                def binned(v):
                    return np.bincount(index,weights=v,minlength=86400//width)
                sec=binned(dt)
                neg=binned(under)
                if width==1:
                    negative_bins=binned((left+right)*.5*dt)< -1e-9
                    for i in np.flatnonzero(negative_bins):
                        orig=raw_bins.pop((h,mask,int(i)))
                        near(sec[i],orig['valid_s'],h)
                        for key,v in cols.items():
                            if len(key)!=1:
                                continue
                            select=index==i
                            joules=(v[:-1][good][select]+v[1:][good][select])*.5*dt[select]
                            near(joules.sum()/sec[i],orig[key+'_W'],h)
                    continue
                energy={k:binned(.5*(v[1:][good]+v[:-1][good])*dt) for k,v in cols.items()if len(k)==1}
                counts=negative_bins.reshape(-1,width).sum(axis=1)
                for j,t in enumerate(sec):
                    wid=f'{h}_{width}_{j*width}'
                    table=lookup[wid]
                    near(t,table['valid_'+mask+'_s'],wid)
                    equal(counts[j],int(table['negative_means_'+mask]),wid)
                    equal(str(bool(t>=.95*width)),table['pass95_'+mask],wid)
                    if t>0:
                        for k,v in energy.items():
                            near(v[j]/t,windows[wid][k+'_'+mask+'_W'],(wid,k))
                    table['strict_negative_'+mask+'_s']=float(neg[j]) if t>0 else None
                if width==60:
                    passed=sec>=.95*width
                    summary.append(dict(host_id=h,mask=mask,component=label,valid_s=float(sec.sum()),
                                        negative_means=int(counts.sum()),strict_negative_s=float(neg.sum()),
                                        strict_negative_pct=float(100*neg.sum()/sec.sum()),
                                        pass95_minute_s=float(sec[passed].sum()),
                                        pass95_negative_s=float(neg[passed].sum()),formal=False))
                else:
                    near(summary[-1]['strict_negative_s'],neg.sum(),(h,mask))
                    near(summary[-1]['valid_s'],sec.sum(),(h,mask))
    require(not raw_bins,'有未复算的一秒负均值')
    return summary



def self_check():
    """Both signs, true zero, boundary roots and insertion of an interior knot."""
    import numpy as np
    x=np.array([0.,0.,-1., 2.,-2.,-1.,0.,1.])
    y=np.array([0.,1., 0.,-2., 1.,-4.,-2.,0.])
    direct=negative_share(x,y)
    require(np.allclose(direct,[0.,0.,1.,.5,2/3,1.,1.,0.],rtol=0,atol=1.e-15),'分段算例')
    for f in (.1,.25,.5,.75,.97):
        mid=x+f*(y-x)
        parts=f*negative_share(x,mid)+(1-f)*negative_share(mid,y)
        require(np.allclose(parts,direct,rtol=0,atol=1.e-15),'节点插入不变性')


def build(out):
    out=Path(out)
    target=out/'audit'
    target.mkdir(exist_ok=True,parents=True)
    files=['raw_inputs.csv','raw_occupancy.csv','raw_windows.csv','raw_dictionary.csv']
    report=target/'raw_findings.md'
    self_check()
    a=Inputs()
    receipts=a.get('inputs/acquired.csv','key','原始计量 SHA-256 与 Parquet 起止位置')
    refs=[k for k in receipts if (k.startswith('../step4/.runtime/h100/turbo') and k.endswith(('.meta','.data'))) or k.startswith('.runtime/raw/turbo/q')]
    raw=['.runtime/raw/sensor.parquet','.runtime/raw/nv.parquet']
    equal(len(refs),122,'CPU 片段')
    absent=[k for k in refs+raw if not (S/k).is_file()]
    if absent:
        require(not any((target/p).exists() for p in files),'临时输出需清空或换新，缺原始数据时不得沿用旧结果')
        report.write_text(f'# O5N 原始复核受限\n\n未找到全部 124 个本机缓存，缺 {len(absent)} 个。'
                          '未执行原始时序检查，仅能按冻结的负差秒均值表回查，不能据此填报严格负时长。\n',
                          encoding='utf8',newline='\n')
        return
    windows=a.get('evidence/windows.csv','window_id','检查逐路均值与时长')
    negative=a.get('orfeo/negatives.csv','host+mask+utc','逐秒核对负均值记录')
    checks=read(target/'handoff_meter.csv')
    require(len(checks)==10752,'先生成全部交接掩码')
    stats=strict_occupancy(sparse_tracks(a,receipts,refs,raw),windows,checks,negative)
    equal(len(stats),14,'O5N 七机双掩码')
    equal(len(a.sources),128,'124 个缓存和 4 张冻结依据')
    columns='window_id host_id duration_s valid_NG_s valid_NGC_s pass95_NG pass95_NGC negative_means_NG negative_means_NGC strict_negative_NG_s strict_negative_NGC_s formal'.split()
    rows=[{k:r[k] for k in columns}for r in checks]
    definitions=[]
    def add(names,u,meaning):
        for k in names.split():
            definitions.append(dict(field=k,unit=u,calculation=meaning,
                                    missing='该窗无共同有效时段时负差秒数为空，不等于零',use='O5N 原始数据复核，仅 X'))
    add('host_id window_id','键','七台主机之一及来源窗')
    add('mask component','类别','NG 检 B，NGC 检 R')
    add('duration_s','s','名义窗宽，60 s 与 900 s 是同一天的两种分箱')
    add('formal','布尔','正式许可，未开通')
    add('valid_NG_s valid_NGC_s valid_s','s','各自掩码线性内插可用区间的有效时长')
    add('negative_means_NG negative_means_NGC negative_means','个','一秒分箱中当秒有效区间平均差额为负的箱数')
    add('pass95_NG pass95_NGC','布尔','本掩码有效时间至少占名义窗的 95%')
    add('strict_negative_s strict_negative_NG_s strict_negative_NGC_s','s','在冻结分段线性插值下，求零交点后积分严格小于零的时长')
    add('strict_negative_pct','%','严格负时长除以同路有效秒，乘 100')
    add('pass95_minute_s pass95_negative_s','s','只在该掩码覆盖达 95% 的 60 秒窗内，分别累计有效秒和严格负秒')
    equal(set(columns)|set(stats[0]),{r['field']for r in definitions},'字典')
    for name,table in zip(files,[a.sources,stats,rows,definitions]):
        write(target/name,table)
    lines=['# O5N 原始计量的负差时长复核','',
           '本地缓存只读。逐项核对原始 IPMI、NVML 文件和 turbostat 的 122 个字节片段与冻结获取表的 SHA-256。'
           '读取 UTC 2026-03-02 七台机器，NVML 按同一时刻实有索引成组，逐帧检查 8 卡或 2 卡集合与非空读数，'
           'CPU 只加 0、1 两个封装，不加 Sum。按各路相邻原始点不跨超过 2 s 的缺口取交集，'
           'NGC 还限每 3 小时前 900 s。没有跨日补点。','',
           '|交集|原负均值箱数|有效 s|严格负 s|有效时长占比 %|合格分钟窗有效 s|其中负 s|',
           '|---|---:|---:|---:|---:|---:|---:|']
    for mask in ('NG','NGC'):
        def total(field):
            return sum(x[field]for x in stats if x['mask']==mask)
        v=total('valid_s')
        neg=total('strict_negative_s')
        lines.append(f"|{mask}|{total('negative_means')}|{v:.6f}|{neg:.6f}|{100*neg/v:.6f}|"
                     f"{total('pass95_minute_s'):.6f}|{total('pass95_negative_s'):.6f}|")
    lines+=['','按每个原始插值节点和整秒边界切分。各段的 NG 差为 B=N−G，NGC 差为 R=N−G−C。'
            '端点差落在 32 倍双精度机器精度乘各路绝对量之和以内视作舍入零。异号时按线性过零点分割，'
            '同为零时无负时长，单点零不占时长。已检查正负和零端点、插入节点前后不变性。','',
            '原始重建逐键核对 1 s 负均值、10,752 窗的有效秒、覆盖门与有效窗内 N、G、C 及差额均值，'
            '60 s 与 900 s 的累计时长相同，不可两次计数。严格负秒描述给定线性插值下的信号，'
            '显示精度用于复算，不代表仪器的时间分辨率或真实硬件负功耗。负差可由计量边界、内部采样或时钟不一致引起。'
            '未获全路输入、物理映射、部署与时钟证据，保留 X，禁止赋予正式值。']
    report.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',type=Path,required=True)
    build(parser.parse_args().output)
