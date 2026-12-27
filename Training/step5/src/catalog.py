"""Source inventory. Local paths are relative to the research repository unless marked otherwise."""
from common import *
def main():
    v=R/'Node/step3/.runtime/hwrev/N03.pdf'
    hub=W/'补充文献/09_任务到设施用电映射/2025_Huber_Parallel_Neural_Training_Energy_arXiv2508.07706.pdf'
    anchors=[(v,'05925cf384a9f404f5f697907d29499acbc0197a3ef4e4419aa15bd6ec496383'),(hub,'4e144d6a6da4fb84efd281e1a9b01a781e13cee12f3fb6180cee0f531e4397e8')]
    assert all(digest(f)==a for f,a in anchors)
    put('audit/external/other_protected.csv',[dict(path_from_workspace=p.relative_to(W).as_posix(),sha256=h,bytes=p.stat().st_size) for p,h in anchors])
    prev=read(PIN/'Training/step2/survey/registry.csv')
    C=read(R/'CPU/step3/02_data_audit/source_audit_summary.csv')
    L=[]
    for z in prev:
        k=z['source_version_id']
        L.append(dict(catalog='Training/step2/survey',local_id=k,name=z['name'],version=z['version'],link=z['origin_url'],
            previous_visit=z['accessed_on'],license_note=z['license_ref'],overlap=z['overlap_group'],historical_reason=z['reason'],
            current_use={'X09':'本次复查 95 份 CSV，按时钟和 CPU 字段限用','X02':'再次核对外部 README，按同源处理','X07':'指向 X09，不重计'}.get(k,'仅继承边界，未纳入本次 CPU 参数')))
    for z in C:
        L.append(dict(catalog='CPU/step3/02_data_audit',local_id=z['source_id'],name='source_audit_summary.csv',version='frozen local',link='CPU/step3/02_data_audit/source_audit_summary.csv',
             historical_reason=z['record_meaning'],n_verified_package=z['n_verified_package'],next_step=z['action'],current_use='原表只读，无经验证完整封装训练参数'))
    put('audit/inherited_catalog.csv',L)
    assert len(prev)==18 and len(C)==10
    print('Catalog',len(L),'sources by original namespace. Recent retrievals are separate.')
if __name__=='__main__':main()
