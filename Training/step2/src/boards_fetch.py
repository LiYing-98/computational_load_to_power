"""Fetch public, pinned S15 protocol and vendor documents. Never run retrieved code."""
from pathlib import Path
import hashlib, json, concurrent.futures, urllib.request, sys, time, re
BASE=Path(__file__).resolve().parents[1]/'.runtime/boards'
BASE.mkdir(exist_ok=True,parents=True)
A='https://raw.githubusercontent.com/prawalpokharel/mlsysim-serverless-gpu-energy-raw/0e712768876ddcc2505d0690c537e0ed3628898b/'
B='https://raw.githubusercontent.com/harvard-edge/cs249r_book/b50b788ba87a2174233c394bf052b8ff214a83cb/mlsysim/paper/'
V='https://www.nvidia.com/en-us/data-center/'
SOURCES={
    'a_parent_runner.py':A.replace('898b/','898b~1/')+'collection/harness/runner.py',
    'a_parent_modal.py':A.replace('898b/','898b~1/')+'collection/harness/modal_app.py',
    'a_parent_measure.py':A.replace('898b/','898b~1/')+'collection/harness/measure.py',
    'a_parent_plan.py':A.replace('898b/','898b~1/')+'collection/harness/plans.py',
    'a_parent_weights.yaml':A.replace('898b/','898b~1/')+'collection/config/workloads.yaml',
    'a_parent_gpus.yaml':A.replace('898b/','898b~1/')+'collection/config/gpus.yaml',
    'gcp.html':'https://docs.cloud.google.com/compute/docs/gpus/',
    'torch_scale.py':'https://raw.githubusercontent.com/pytorch/pytorch/v2.5.1/torch/amp/grad_scaler.py',
    'torch_scale27.py':'https://raw.githubusercontent.com/pytorch/pytorch/v2.7.1/torch/amp/grad_scaler.py',
    'nemo.html':'https://docs.nvidia.com/nemo/automodel/get-started/configuration',
    'b200_modal.html':'https://modal.com/blog/introducing-b200-h200',
    'hf446_loss.py':'https://raw.githubusercontent.com/huggingface/transformers/v4.46.3/src/transformers/loss/loss_utils.py',
    'hf455_loss.py':'https://raw.githubusercontent.com/huggingface/transformers/v4.55.2/src/transformers/loss/loss_utils.py',
    'hf446_qwen.py':'https://raw.githubusercontent.com/huggingface/transformers/v4.46.3/src/transformers/models/qwen2/modeling_qwen2.py',
    'hf446_gpt.py':'https://raw.githubusercontent.com/huggingface/transformers/v4.46.3/src/transformers/models/gpt2/modeling_gpt2.py',
    'hf455_qwen.py':'https://raw.githubusercontent.com/huggingface/transformers/v4.55.2/src/transformers/models/qwen2/modeling_qwen2.py',
    'hf455_gpt.py':'https://raw.githubusercontent.com/huggingface/transformers/v4.55.2/src/transformers/models/gpt2/modeling_gpt2.py',
    'amp.html':'https://docs.pytorch.org/docs/stable/notes/amp_examples.html',
    'lenovo-b200.pdf':'https://lenovopress.lenovo.com/lp2226.pdf',
    'lenovo-h200.pdf':'https://lenovopress.lenovo.com/lp1944.pdf',
    'a_git.json':'https://api.github.com/repos/prawalpokharel/mlsysim-serverless-gpu-energy-raw/commits/0e712768876ddcc2505d0690c537e0ed3628898b',
    'a_weights.yaml': A+'collection/config/workloads.yaml',
    'a_asrun.txt': A+'collection/SHA256SUMS-as-run',
    'a_measure.py': A+'collection/harness/measure.py',
    'a_plan.py': A+'collection/harness/plans.py',
    'a100.pdf': 'https://www.nvidia.com/content/dam/en-zz/Solutions/Data-Center/a100/pdf/nvidia-a100-datasheet-us-nvidia-1758950-r4-web.pdf',
    'hgx.html': 'https://docs.nvidia.com/reference-architectures/hgx-ai-factory-h100-h200-b200/components',
    'lenovo-b200.html':'https://lenovopress.lenovo.com/lp2226-thinksystem-nvidia-b200-180gb-1000w-gpu',
    'lenovo-h200.html':'https://lenovopress.lenovo.com/lp1944-nvidia-h200-141gb-gpu',
    'modal.html':'https://modal.com/docs/guide/gpu',
    'a_training.py': A+'collection/harness/workloads/training.py',
    'a_modal.py': A+'collection/harness/modal_app.py',
    'a_runner.py': A+'collection/harness/runner.py',
    'a_info.md': A+'collection/README.md',
    'a_gpus.yaml': A+'collection/config/gpus.yaml',
    'a_license': A+'LICENSE',
    'b_measure.py': B+'scripts/measure_gpu_energy.py',
    'b_launch.py': B+'scripts/modal_gpu_energy.py',
    'b_readme.md': B+'data/gpu-energy-boards/README.md',
    't4.html': V+'tesla-t4/',
    'a100.html': V+'a100/',
    'h100.html': V+'h100/',
    'h200.html': V+'h200/',
    'l4.html': V+'l4/',
    'a10.html': V+'products/a10-gpu/',
    'b200.html': V+'dgx-b200/',
}
def fetch(name):
    url=SOURCES[name]
    path=BASE/name
    log=BASE/(name+'.json')
    if path.exists():
        assert hashlib.sha256(path.read_bytes()).hexdigest()==json.loads(log.read_text())['sha256']
        return
    row=dict(name=name,url=url,access='2026-12-24')
    for _ in range(2):
        try:
            req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0 (compatible; Research source check)'})
            with urllib.request.urlopen(req,timeout=18) as f:
                body=f.read(4800000)
                row.update(final_url=f.geturl(),result=str(f.status),bytes=len(body),sha256=hashlib.sha256(body).hexdigest())
            path.write_bytes(body)
            row.pop('error',None)
            break
        except Exception as e:
            row.update(result='unavailable',error=str(e)[:140])
            time.sleep(.5)
    log.write_text(json.dumps(row,ensure_ascii=True,indent=2),encoding='utf8')
    print(name,row['result'],row.get('bytes'),row.get('error'),flush=True)
if __name__=='__main__':
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(fetch,sys.argv[1:] or SOURCES))
