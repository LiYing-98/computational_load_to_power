"""Explicit Node v6.2 GPU-only adapter. No snapshot, training or measured label path."""
import atexit
from copy import deepcopy
from functools import lru_cache
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import sys
import tempfile

BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
WORK = BASE / ".runtime/live"
PIN_FILE = BASE / "src/live_pins.json"
CAT = "step5/.packages/catboost/"
MATRIX = "step8/02_feature_engineering/feature_contract.json"
FROZEN = "step8/08_confirmatory/predictions/Candidate_L1.parquet"
PRESETS = {"P0010": ("B200", 4), "P0123": ("B200", 1)}
SOURCE = "Node/step6/src/engine6.py#solve"
PEAK = "x_hardware_precision_matched_peak_compute_tflops"


def digest(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def signature(value):
    raw = json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


def read_pins():
    raw = json.loads(PIN_FILE.read_bytes())
    if signature(raw) != "60c6e2eb415e77dfa30369062eb649cb47e84c1e7ce7a299e856901112051948":
        raise ValueError("live_pins.json 与研究登记不符")
    return raw


def route(path):
    if path.startswith(CAT):
        return "package"
    if path.startswith("cluster/"):
        return "preset"
    if path == FROZEN:
        return "frozen"
    if path.endswith("/model_pipeline.joblib") or path.startswith(("step8/scripts/", "step8/__")):
        return "artifact"
    return "both"


def source(path):
    if path.startswith("cluster/step1/"):
        return BASE / path.removeprefix("cluster/step1/")
    return ROOT / path


def require_file(path, sha):
    p = source(path)
    if not p.is_file():
        raise FileNotFoundError("上游缺件 " + path)
    if digest(p) != sha:
        raise ValueError("上游版本或摘要不符 " + path)
    return p


class _Session:
    """Copy only authenticated code, features and weights into a fresh in-stage tree."""

    def __init__(self):
        sys.dont_write_bytecode = True
        self.pins = read_pins()
        self.version = signature(self.pins)
        WORK.mkdir(parents=True, exist_ok=True)
        self.home = tempfile.TemporaryDirectory(dir=WORK, prefix="api-")
        self.root = Path(self.home.name)
        self.loaded = set()
        self.sources = {}
        try:
            self._setup()
        except Exception:
            self.home.cleanup()
            raise
        atexit.register(self.home.cleanup)

    def _setup(self):
        self.stage("both")
        for mod in ("base6", "anchor6", "engine6", "predict_power_ratio", "ratio_methods", "step8"):
            if mod in sys.modules:
                raise ValueError("已导入其他上游实例，请在干净进程执行 " + mod)
        sys.path[:0] = [str(self.root / "Node/step6/src"), str(self.root / "step8_exp_1_2/scripts"),
                        str(self.root)]
        prev = os.environ.get("MPLCONFIGDIR")
        try:
            import engine6
            import anchor6
        finally:
            if prev is None:
                os.environ.pop("MPLCONFIGDIR", None)
            else:
                os.environ["MPLCONFIGDIR"] = prev
        if anchor6.ROOT != self.root or engine6.HERE != self.root / "Node/step6":
            raise ValueError("上游导入路径不一致")
        self.engine, self.anchor = engine6, anchor6
        self.contract = json.loads((self.root / MATRIX).read_bytes())["levels"]["L1"]

    def stage(self, branch):
        if branch in self.loaded:
            return
        for path, sha in self.pins.items():
            if route(path) != branch:
                continue
            p = require_file(path, sha)
            if branch != "package":
                local = self.root / path
                local.parent.mkdir(parents=True, exist_ok=True)
                data = p.read_bytes()
                if hashlib.sha256(data).hexdigest() != sha:
                    raise ValueError("源在隔离过程中发生变化 " + path)
                local.write_bytes(data)
            self.sources[path] = sha
        self.loaded.add(branch)
        if branch == "package":
            # Interpreter dependency only. -B is enforced above. Never copy or load other weights.
            sys.path.append(str(ROOT / "step5/.packages"))

    def ready(self, mode):
        self.stage(mode)
        if mode == "artifact" and importlib.util.find_spec("catboost") is None:
            self.stage("package")

    @lru_cache(None)
    def profile(self, ref):
        path = "cluster/step1/examples/upstream/profile_" + ref + ".json"
        p = require_file(path, self.pins[path])
        self.sources[path] = self.pins[path]
        return json.loads(p.read_bytes())["anchor"]["features"]

    @lru_cache(None)
    def lookup(self, ref):
        self.stage("frozen")
        table = self.anchor.frozen("L1")
        if ref not in table.index:
            return None
        row = self.anchor.design("L1")[0].loc[ref]
        return str(row["x_hardware_gpu_model"]), int(row["x_hardware_num_gpus"])


@lru_cache(maxsize=1)
def _session():
    return _Session()


def artifact_key(features):
    """Match upstream's original key serialization, including numeric types."""
    return "profile_" + hashlib.sha256(json.dumps(features, sort_keys=True).encode()).hexdigest()[:16]


def _canonical_features(ref_id, features, preset):
    # Keep known signatures stable for equivalent integral inputs (e.g. 4 and 4.0).
    # The caller has already checked types and exact field coverage.
    if ref_id in PRESETS:
        return preset if features == preset else None
    return features


def _deployment_id(service, ref_id, ids):
    return "run-" + json.dumps([service, ref_id, ids], separators=(",", ":"))


def _valid(features, contract):
    extra = set(features) - set(contract["columns"])
    if extra:
        return "事前 L1 契约外字段，禁止身份、功率或标签 " + ",".join(sorted(extra)), True
    for key, value in features.items():
        if key in contract["categorical"]:
            if not isinstance(value, str) or not value.strip():
                return "非空类别要求 " + key, True
        elif value is None and key == PEAK:
            continue
        elif type(value) not in (float, int) or not math.isfinite(value) or value <= 0:
            return "应为有限正数 " + key, True
    missing = set(contract["columns"]) - set(features)
    if missing:
        return "缺少 L1 事前特征 " + ",".join(sorted(missing)), False
    return "", False


def _unavailable(error):
    if isinstance(error, ImportError):
        return "缺少模型依赖 " + str(error.name)
    if isinstance(error, OSError) and error.filename:
        return "模型文件不可用 " + Path(error.filename).name
    return str(error).replace(str(ROOT), "<repo>")


class Live:
    """One cache per evaluation, keyed by complete deployment + features + mapping + version."""

    def __init__(self):
        self.cache, self.trace = {}, []
        self.session = None
        self.error = ""
        try:
            self.session = _session()
        except (ValueError, OSError, ImportError) as exc:
            self.error = _unavailable(exc)

    def identity(self, mode, ref_id):
        if ref_id in PRESETS:
            return PRESETS[ref_id]
        if mode == "frozen" and self.session:
            try:
                return self.session.lookup(ref_id)
            except (ValueError, OSError, ImportError):
                return None
        return None

    def __call__(self, mode, ref_id, rho, features=None):
        return self.mapped(mode, ref_id, rho, features, group_id="isolated", service="one",
                           ids=None, slots=None)

    def mapped(self, mode, ref_id, rho, features=None, *, group_id, service, ids, slots):
        """Cluster owns real clock and idle accounting. Pass only one active instance to Node."""
        result = dict(ref_id=ref_id, mode=mode, level="L1", rho=rho, feature_key=None,
                      prediction_key=None, reference_W=None, k=None, G_group_W=None,
                      support_status="unavailable", gpu_model=None, gpu_count=None,
                      transfer_validation_status="not_yet_validated", source_path=SOURCE,
                      reason="", warnings=[], invalid_input=False)
        def stop(reason, invalid=False, status="unavailable"):
            return dict(result, reason=reason, invalid_input=invalid, support_status=status)
        if mode not in ("frozen", "artifact") or not isinstance(ref_id, str) or not ref_id.strip():
            return stop("未声明实调方法或部署", True)
        if features is not None and (mode != "artifact" or type(features) is not dict):
            return stop("仅 artifact 接受特征字典", True)
        if rho is not None and (type(rho) not in (int, float) or not math.isfinite(rho) or rho < 0):
            return stop("相对需求非法", True)
        if self.error:
            return stop(self.error)
        s = self.session
        anchor = dict(method=mode, level="L1", rho=None if rho is None else float(rho))
        try:
            if mode == "artifact":
                preset = None
                if ref_id in PRESETS:
                    preset = s.profile(ref_id)
                    if features is None:
                        features = preset
                elif features is None:
                    return stop("未提供新部署 L1 事前特征")
                elif re.fullmatch(r"P[0-9]+", ref_id):
                    return stop("用户特征不得占用历史键，请使用新部署名称", True)
                err, invalid = _valid(features, s.contract)
                if err:
                    return stop(err, invalid)
                features = _canonical_features(ref_id, features, preset)
                if features is None:
                    return stop("已发布部署特征冲突，变更后须使用新键", True)
                anchor["features"] = deepcopy(features)
                name, n = features["x_hardware_gpu_model"], features["x_hardware_num_gpus"]
                if int(n) != n:
                    return stop("卡数须为正整数", True)
                n = int(n)
                profile = artifact_key(features)
            else:
                identity = s.lookup(ref_id)
                if not identity:
                    return stop("冻结预测无此部署")
                name, n = identity
                anchor["ref_id"] = ref_id
                profile = ref_id
            result.update(gpu_model=name, gpu_count=n, feature_key=profile)
            if ref_id in PRESETS and (name, n) != PRESETS[ref_id]:
                return stop("部署与上游硬件身份不符", True)
            if ids is None:
                if n > 10000:
                    return stop("组过大，需显式物理卡清单")
                slots, ids = n, list(range(n))
            if (type(slots) is not int or slots <= 0 or len(ids) != n
                    or not all(type(i) is int and 0 <= i < slots for i in ids) or len(set(ids)) != n):
                return stop("参与卡映射冲突", True)
            q = dict(op="node", state="S2", boundary="AC_input", host_id="template-" + group_id,
                     deployment_id=_deployment_id(service, ref_id, ids),
                     installed_ids=list(map(str, range(slots))), active_gpu_ids=list(map(str, ids)),
                     scope="all" if slots == n else "active", anchor=anchor)
            cache_key = signature([s.version, group_id, service, ref_id, q])
            if cache_key in self.cache:
                return deepcopy(self.cache[cache_key])
            s.ready(mode)
            response = s.engine.solve(q)
            self.trace.append(dict(version=s.version, request_sha256=signature(q), request=q, response=response))
            result.update(request_sha256=signature(q), model_version=s.version, node_scope=q["scope"],
                          node_status=response["status"], node_reason=response["reason"])
            if response["status"] == "rejected":
                msg = response["reason"]
                return stop(msg, not any(w in msg for w in ("无冻结规格依据", "未知模型架构口径")))
            if response.get("unmapped_group_W") is not None or not response.get("prediction_key"):
                return stop(response["reason"] or "未定位模型输出")
            expected = dict(host_id=q["host_id"], deployment_id=q["deployment_id"],
                            installed_ids=sorted(q["installed_ids"]), active_gpu_ids=sorted(q["active_gpu_ids"]),
                            scope=q["scope"], boundary="AC_input", info_mode="P", method=mode, level="L1",
                            prediction_key=profile + "/L1/" + str(anchor["rho"]), gpu_count=n, gpu_model=name,
                            reference_source="predicted", uses_measured_reference=False, formal=False,
                            transfer_status="not_yet_validated", B_W=None, N_W=None)
            conflicts = [k for k, v in expected.items() if k not in response or response[k] != v]
            if conflicts:
                return stop("上游身份、口径或权限异常 " + ",".join(conflicts))
            g, k, w = (response[a] for a in ("G_group_W", "k", "reference_W"))
            status = response["support_status"]
            if g is not None and (k is None or w is None or abs(g - w*k) > 1e-6 or
                                  not ((rho == 1 and k == 1 and status == "defined_reference_anchor")
                                       or (0 < rho < 1 and status == "observed_neighbourhood"))):
                return stop("功率与支持域不一致")
            result.update({key: response[key] for key in ("reference_W", "k", "G_group_W", "support_status",
                           "prediction_key", "warnings", "regime", "model_id")})
            result["reason"] = "" if g is not None else response["reason"]
            self.cache[cache_key] = deepcopy(result)
            return result
        except (ValueError, ImportError, OSError, KeyError, OverflowError) as exc:
            return stop(_unavailable(exc))
