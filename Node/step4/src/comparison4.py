"""Fixed deployment checks. P never borrows the test host. K uses only disjoint calibration windows."""
from common4 import *
pred=[];folds=[]
def put(id,fold,key,mode,target,h,group,t,p,cal,ids,desc='',note='',**more):
 pred.append(dict(evaluation_id=id,fold_id=fold,prediction_id='Dpred%05d'%(len(pred)+1),model_id=key,mode=mode,target=target,host_id=h,dependency_group=group,case_id=group,truth_W=t,prediction_W=p,error_W=p-t if p!=''else'',donor_ids='',calibration_windows=cal,test_window_ids=ids,training_manifest=fold,available=p!='',reason=note,condition=desc,**more))
def train(f,h,cal,test,feat,detail):
 assert not set(cal)&set(test)
 folds.append(dict(fold_id=f,calibration=' '.join(cal),test=' '.join(test),host_id=h,features=feat,overlap=0,detail=detail))
def fit(X,Y):
 avg=st.mean(X);m=st.mean(Y);ss=sum((u-avg)**2 for u in X)
 assert ss>0
 slope=sum((x-avg)*(y-m)for x,y in zip(X,Y))/ss
 return m-slope*avg,slope,1/len(X)+max((x-avg)**2 for x in X)/ss
def blackwell():
 curves=[];summ=[];adj=[]
 for (m,),g in groups(read('audit/blackwell.csv'),'model').items():
  dep='BWQ'if m.startswith('Q')else 'BWG';label=m
  g.sort(key=lambda r:int(r['req_s']))
  y=[float(r['C_W'])for r in g];n=[float(r['N_W'])for r in g];x=[int(r['req_s'])for r in g]
  ids=['B'+r['summary_id']for r in g]
  for i,r in enumerate(g):
   curves.append(dict(deployment_id=dep,model=m,rate=x[i],C_W=y[i],N_W=n[i],G_W=r['G_W'],tok_s=r['output_tokens_per_s'],vs_1_W=y[i]-y[0],warning='饱和段附近，吞吐回落'if dep=='BWQ'and i==4 else'控制请求率非完成量'))
   if i:
    adj.append(dict(deployment_id=dep,model=m,from_rate=x[i-1],to_rate=x[i],dCPU_W=y[i]-y[i-1],dNode_W=n[i]-n[i-1],dGPU_W=float(r['G_W'])-float(g[i-1]['G_W']),dR_calc_W=(n[i]-n[i-1])-(y[i]-y[i-1])-(float(r['G_W'])-float(g[i-1]['G_W'])),role='整机观测与CPU同表，R倒算仅核算术'))
  a,b,lev=fit(list(range(5)),y)
  summ.append(dict(dep=dep,model=m,mean_W=st.mean(y),range_W=max(y)-min(y),one_MAE_W=st.mean(abs(v-y[0])for v in y[1:]),CPU_4_8=y[3]-y[2],node_4_8=n[3]-n[2],end_W=y[-1]-y[0],slope_per_doubling=b,max_hat=lev,n=5,windows_per_mean=3,seconds_per_window=300))
  train(dep+'K1','BW',ids[:1],ids[1:],'同部署常量','每部署 1 req/s 3×300 秒均值。4个评分均值共享标定，不参与拟合。')
  for j in range(1,5):
   put('BW_K1',dep+'K1','M2','K','C2','BW',dep+'_'+str(x[j]),y[j],y[0],ids[0],ids[j],m,rate=x[j])
  # Two held-out rates paired consecutively with a fixed training set; identical support, no target labels at inference.
  for k in range(1,5):
   test=[k-1,k];cal=[j for j in range(5)if j not in test]
   tr=[ids[i]for i in cal];te=[ids[i]for i in test]
   fold=dep+'Kadj'+str(k);cy=[y[i]for i in cal];a,b,lev=fit(cal,cy)
   info='同部署隔离相邻两档；每折9个300s汇总前窗的名义支持，独立性未知。'
   train(fold,'BW',tr,te,'log2(rate)及截距，秩2',info)
   for model in ['M2','M3']:
    est=[st.median(cy)if model=='M2'else a+b*j for j in test]
    for j,v in zip(test,est):
     put('BW_Kadj',fold,model,'K','C2','BW',fold+'_'+str(j),y[j],v,' '.join(tr),ids[j],m,rate=x[j],max_hat=lev if model=='M3'else'',outside=max(min(cal)-j,j-max(cal),0))
    put('BW_Kadj',fold,model,'K','dC22','BW',fold,y[k]-y[k-1],est[1]-est[0],' '.join(tr),' '.join(te),m,rate=x[k],max_hat=lev if model=='M3'else'',outside=max(min(cal)-min(test),max(test)-max(cal),0))
 out('parameters/blackwell_curve.csv',curves);out('validation/blackwell_summary.csv',summ);out('validation/blackwell_adjacent.csv',adj)
 print('BW',summ)
def deployment():
 # Cross-deployment K transfer and a common two-anchor test: keep anchors disjoint from every score.
 g=list(groups(read('audit/blackwell.csv'),'model').values())
 for z in g:z.sort(key=lambda a:int(a['req_s']))
 key=lambda x:'B'+x['summary_id']
 for i,group in enumerate(g):
  name=group[0]['model'];other=g[1-i]
  for exp in ('other_deployment','shared_anchors'):
   cal=other if exp=='other_deployment'else[g[0][0],g[1][0]]
   test=group if exp=='other_deployment'else group[1:]
   f='BX'+str(i)+exp;train(f,'BW',list(map(key,cal)),list(map(key,test)),'整组中位数或本部署锚点','同机异部署五均值移用，或两部署各1 req/s均值作标定')
   for r in test:
    for model in ['M0','M1','M2']:
     c=cal if model!='M2'else[x for x in cal if x['model']==name]
     z=st.median(float(x['C_W'])for x in c)if c else''
     put('BW_'+exp,f,model,'K','C2','BW',key(r),float(r['C_W']),z,' '.join(map(key,c)),key(r),name,'' if c else '无本部署的标定参考',rate=r['req_s'])
def ml():
 # Exploratory, no physical machine identity: withhold model, not a claim about new machines.
 a=read('audit/mlenergy.csv')
 for fold in ['development','confirmatory']:
  if fold not in [r['split'].lower() for r in a]:continue
  dev=[r for r in a if r['split'].lower()=='development']
  for (m,),test in groups([r for r in a if r['split'].lower()==fold],'model').items():
   tr=[r for r in dev if r['model']!=m]
   if not tr:continue
   fid='ML'+test[0]['id']
   train(fid,'MLunknown',[r['id']for r in tr],[r['id']for r in test],'同模型留出，非跨机','开发集留一模型，历史确认仅用开发训练；主机未知，禁作P')
   for key,fs in [('M0',[]),('M1',['task']),('M2',['task','cards']),('M3',['task','cards','cap'])]:
    d=groups(tr,*fs)
    for r in test:
     pool=d.get(tuple(r[f]for f in fs),[])
     z=st.median(float(x['P_W'])for x in pool)if pool else ''
     put('ML_'+fold,fid,key,'X','C2_proxy','MLunknown',r['id'],float(r['P_W']),z,'见折表',r['id'],m,''if pool else'未见该档，拒答')
def metrics():
 out('validation/extra_predictions.csv',pred,header('predictions'));out('validation/extra_folds.csv',folds)
 ans=[]
 for (group,target),data in groups(pred,'evaluation_id','target').items():
  sub=groups(data,'model_id')
  common=set.intersection(*[{r['dependency_group']for r in z if r['available']}for z in sub.values()])
  for (model,),z in sub.items():
   for support in ('own','common'):
    sel=[r for r in z if r['available']and (support=='own'or r['dependency_group']in common)]
    if not sel:continue
    e=[r['error_W']for r in sel];a=list(map(abs,e))
    cut=1 if group=='BW_Kadj'and target=='dC22'else None
    def sign(x):return 0 if abs(x)<=cut else 1 if x>0 else -1
    ans.append(dict(evaluation=group,target=target,model=model,support=support,n=len(a),denominator=len(z),coverage=len(sel)/len(z),hosts='unknown' if group.startswith('ML')else len({r['host_id']for r in sel}),unique_test_windows=len(set(' '.join(r['test_window_ids']for r in sel).split())),MAE_W=st.mean(a),bias_W=st.mean(e),P90_W=pct(a,.9),max_abs_W=max(a),sign_band_W=cut,direction_match=st.mean(int(sign(r['truth_W'])==sign(r['prediction_W']))for r in sel)if cut else '',**{'within_'+str(b)+'W':st.mean(int(v<=b)for v in a)for b in (5,10,20,50)}))
 out('validation/extra_metrics.csv',ans)
 print([(r['evaluation'],r['target'],r['model'],r['n'],round(r['MAE_W'],3))for r in ans if r['support']=='own'])
if __name__=='__main__':blackwell();ml();deployment();metrics()
