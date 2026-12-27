"""Copy only the runtime to prove there is no dependency on the kit or upstream tree."""
import csv
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class PortableTests(unittest.TestCase):
    def test_isolated_runtime_and_parameters(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)/"独立 空间"
            (folder/"data/profiles").mkdir(parents=True)
            for name in ("external.py","batch.py","data/catalog.csv","data/profile.json","data/server_day.csv"):
                shutil.copyfile(ROOT/name,folder/name)
            args = [sys.executable,"-B",str(folder/"batch.py")]
            def execute(name, *params):
                target = folder/(name+".csv")
                subprocess.run([*args,"--out",str(target),*params],cwd=tmp,check=True,
                               stdout=subprocess.PIPE,stderr=subprocess.PIPE)
                with target.open(encoding="utf-8-sig", newline="") as f:
                    return next(csv.DictReader(f))
            self.assertEqual(execute("none")["external_status"],"not_connected")
            before = execute("demo","--profile","demo32")
            opt = json.loads((folder/"data/profile.json").read_text(encoding="utf8"))
            opt.update(id="site-x",hosts_per_block=100, basis="自定义试验")
            (folder/"data/profiles/new.json").write_text(json.dumps(opt),encoding="utf8")
            site = execute("site","--profile","site-x")
            self.assertAlmostEqual(float(site["shared_kW"])*4,float(before["shared_kW"]))
            catalog = folder/"data/catalog.csv"
            catalog.write_text(catalog.read_text(encoding="utf8").replace(",662,",",762,"),encoding="utf8")
            after = execute("new","--profile","site-x")
            self.assertAlmostEqual(float(after["shared_kW"])-float(site["shared_kW"]),0.1)
            self.assertEqual(after["network_kW"],site["network_kW"])
            self.assertEqual(after["rack_it_kW"],site["rack_it_kW"])
