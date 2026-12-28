"""Average card-level checks and optional planning caps for supported job-events."""
from core import Q, exact_keys, need, num, table
from plan import valid_memo

SOURCES = ('enforced_W', 'configured_W', 'tdp_W')
GPU_COLUMNS = (
    'job configuration start_s end_s age_s gpu_branch cpu_branch hosts_per_job '
    'mode source limit_W exceeded applied raw_card_W used_card_W raw_G_W used_G_W '
    'raw_job_G_W used_job_G_W Cp_W raw_K_W used_K_W raw_N_W used_N_W '
    'raw_N_reason used_N_reason reason').split()


def check_gpu_tables():
    """Detect invalid source values before arithmetic can obscure their provenance."""
    for name, fields in (
        ('frozen.csv', ('card_W', 'G_W')),
        ('lora.csv', ('H_W_card',)),
        ('profiles.csv', ('plateau_W4', 'fallback_W4')),
        ('templates.csv', ('level_W4',)),
    ):
        for line, row in enumerate(table(name), 2):
            for field in fields:
                value = row.get(field)
                try:
                    ok = Q(value) >= 0
                except (ValueError, ArithmeticError, TypeError):
                    ok = False
                need(ok, f'GPU_DATA_INVALID {name} 第 {line} 行 {field}={str(value)[:60]}，须为非负有限功率')


def ac(model):
    if model is None:
        return None, 'N_UNKNOWN'
    if model['node_W'] is None:
        return None, 'OUT_OF_CURVE'
    return model['node_W'], ''


class Limits:
    def __init__(self, job, request):
        self.job = job
        given = 'gpu_limit' in request
        spec = request.get('gpu_limit', {})
        exact_keys(spec, '', 'mode basis ' + ' '.join(SOURCES))
        self.mode = spec.get('mode', 'check') if given else 'off'
        need(not given or self.mode in ('check', 'cap'), 'gpu_limit.mode 仅支持 check 或 cap')
        values = {k:num(spec[k], 'pos') for k in SOURCES if k in spec}
        basis = spec.get('basis', {})
        exact_keys(basis, ' '.join(values))
        for description in basis.values():
            valid_memo(description)
        if len(set(values.values())) > 1:
            job.flags.add('GPU_LIMIT_DIFFER')
        self.source = next(iter(values), 'none')
        self.limit = values.get(self.source)
        if self.limit is None:
            need(self.mode != 'cap', 'cap 必须给出有依据的 W/卡限值')
            if given:
                job.flags.add('GPU_LIMIT_UNKNOWN')
            self.reason = '未给限值，检查待定' if given else '未请求检查'
        else:
            self.reason = '取有效来源中优先级最高项，执行值、配置值、板型 TDP 依次排列'
        self.exceeded = self.applied = Q()
        self.raw_ws = self.used_ws = Q()
        self.rows = []

    def segment(self, a, b, raw, c, gb, cb, age, model, why):
        """Record once per job on the pre-existing event clock, before membership expansion."""
        task = self.job
        need(isinstance(raw, Q) and raw >= 0,
             f'GPU_DATA_INVALID {task.name} {gb} {a} s，四卡原始功率须为非负有限量')
        row = dict.fromkeys(GPU_COLUMNS)
        row.update(job=task.name, configuration=task.cfg, hosts_per_job=task.n,
                   gpu_branch=gb, cpu_branch=cb, age_s=age, start_s=a, end_s=b,
                   mode=self.mode, source=self.source, limit_W=self.limit, reason=why)
        self.rows.append(row)
        if why:
            row.update(raw_N_reason=why, used_N_reason=why)
            return None, None
        x = raw / 4
        exceeds = None if self.limit is None else x > self.limit
        applied = self.mode == 'cap' and exceeds is True
        if exceeds:
            task.flags.add('GPU_LIMIT_EXCEEDED')
            self.exceeded += b - a
        if applied:
            task.flags.add('GPU_LIMIT_APPLIED')
            self.applied += b - a
        y = self.limit if applied else x
        g = 4 * y
        used = task.supply(g, c) if applied else model
        r, raw_reason = ac(model)
        n, used_reason = ac(used)
        if used_reason:
            task.flags.add(used_reason)
        if raw_reason and raw_reason != used_reason:
            task.flags.add('RAW_' + raw_reason)
        if used and n is not None and used['model'] == 'M3' and used['Rp_cond_W'] < 0:
            task.flags.add('B_BELOW_CPU_PROXY')
        row.update(exceeded=exceeds, applied=applied, raw_card_W=x, used_card_W=y,
                   raw_G_W=raw, used_G_W=g, raw_job_G_W=raw*task.n,
                   used_job_G_W=g*task.n, Cp_W=c, raw_K_W=raw+c, used_K_W=g+c,
                   raw_N_W=r, used_N_W=n, raw_N_reason=raw_reason, used_N_reason=used_reason)
        self.raw_ws += raw * task.n * (b-a)
        self.used_ws += g * task.n * (b-a)
        return g, n

    def detail(self):
        t = self.job.covered
        return dict(mode=self.mode, source=self.source, limit_W=self.limit, reason=self.reason,
                    covered_s=t, missing_s=self.job.end-self.job.start-t,
                    exceeded_s=self.exceeded if t and self.limit is not None else None,
                    applied_s=self.applied if t else None,
                    raw_job_G_kWh=self.raw_ws/3600000 if t else None,
                    used_job_G_kWh=self.used_ws/3600000 if t else None,
                    segments=self.rows)
