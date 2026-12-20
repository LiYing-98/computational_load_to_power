"""Fetch public originals for local audit only. No downloaded code is executed."""
from common4 import *
import urllib.request as u
from concurrent.futures import ThreadPoolExecutor
repo='https://raw.githubusercontent.com/nsfcac/Power_Profiler/2b1b1d82d943ae383ed8ef014dab49097d1fd4d6/'
files={'PROF.csv':repo+'cpu_1_hour.csv','PROFscript.txt':repo+'idle_cpu.py','README.txt':repo+'README.md','PROFpdf.pdf':repo+'comprehensive_power_analysis.pdf',
'meta.json':'https://api.github.com/repos/nsfcac/Power_Profiler/commits/main',
'7313.html':'https://metebalci.com/blog/epyc-energy-consumption-test/',
'9686.html':'https://beta.level1techs.com/articles/zen-6-epyc-launch','HPEC.pdf':'https://ieee-hpec.org/2019/2019Program/program_htm_files/96.pdf',
'TU.pdf':'https://tu-dresden.de/zih/forschung/ressourcen/dateien/projekte/energyefficiency/2024-Ilsche-optimizing-idle-power-of-hpc-systems-authorversion.pdf?lang=en'}
files.update({'Variations.pdf':'https://research.spec.org/icpe_proceedings/2016/proceedings/p147.pdf','Java.pdf':'https://www.retit.de/wp-content/uploads/2025/04/devopssustain25-final80.pdf','MAGMA.pdf':'https://icl.utk.edu/files/publications/2015/icl-utk-798-2015.pdf','VM.pdf':'https://www.sfu.ca/~rws1/papers/Power-Consumption-of-Virtual-Machines-with-Network-Transactions.pdf','IIT.pdf':'https://www.cse.iitd.ac.in/~sbansal/col862-lpc/reports/Server.pdf'})
files.update({'Policy.pdf':'https://fan-yao.com/paper/2017_GLOBECOM_tsbat.pdf','JavaAlt.pdf':'https://retit.de/wp-content/uploads/2025/04/devopssustain25-final80.pdf'})
files.update({'NSF.pdf':'https://par.nsf.gov/servlets/purl/10110029','UCF.pdf':'https://casrl.ece.ucf.edu/wp-content/uploads/2021/11/2019-TGCN-TSBatPro.pdf','GWU.pdf':'https://www2.seas.gwu.edu/~guruv/fyao.pdf','ACM.pdf':'https://dl.acm.org/doi/pdf/10.1145/3696630.3728709'})
D=R/'.runtime/idle'
def fetch(k):
 p=D/k
 if p.exists():return
 try:
  with u.urlopen(u.Request(files[k],headers={'User-Agent':'power-study-audit/1.0'}),timeout=45)as f:
   b=f.read(60000001)
   assert len(b)<=60000000 and (not k.endswith('pdf') or b.startswith(b'%PDF')) and (not k.endswith('csv') or b.startswith((b'timestamp',b'\xef\xbb\xbf',b'"',b'cpu')))
   p.write_bytes(b);print(k,len(b),sha(p),flush=True)
 except Exception as e:print(k,type(e).__name__,str(e)[:110],flush=True);return k
if __name__=='__main__':
 D.mkdir(exist_ok=True,parents=True)
 with ThreadPoolExecutor(4)as pool:
  failed=list(filter(None,pool.map(fetch,sys.argv[1:]or ('PROF.csv','PROFscript.txt','README.txt','PROFpdf.pdf','7313.html','9686.html','HPEC.pdf','MAGMA.pdf','NSF.pdf','UCF.pdf','Variations.pdf'))))
 if failed:raise SystemExit('Failure '+repr(failed))
