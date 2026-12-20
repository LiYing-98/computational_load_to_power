"""Targeted hardware transcription. Verify the source IDs before updating any records.

The audit always uses the pre-revision values of publication 3f402d2 as the
left-hand side, including when the revised file is checked a second time.
No network, training or paper cache is required for the normal path.
"""
import re
import sys
from decimal import Decimal
from common3 import R, read, out, sha
from accounting import strict_gaps

BASELINE = '3f402d2234c57507cd2950ad13029f95e24f3d85'
PAPER = {
    'N03': ('KosDOI.pdf', '10.2298/CSIS240722023K',
            'https://doiserbia.nb.rs/img/doi/1820-0214/2025/1820-02142500023K.pdf',
            'https://www.comsis.org/pdf.php?id=17544',
            '05925cf384a9f404f5f697907d29499acbc0197a3ef4e4419aa15bd6ec496383'),
    'N09': ('AgentPower.pdf', 'arXiv:2609.29707v2',
            'https://arxiv.org/pdf/2609.29707v2',
            'https://arxiv.org/pdf/2609.29707',
            '2f4f43708cc0e6f023bf2c44c0abc78601061590401dcc1169382fab16175150'),
}
N03_CONFIG = '§6.1，印刷页 571'
N03_POWER = '§6.3 表3及表后段，印刷页 574'
N09_CONFIG = '§II-D Experimental Setup'
N09_POWER = '§II-A 硬件计量'
N09_IDLE = '§III-A 表 I 后正文'
# field, baseline value, corrected or confirmed value, PDF page, source locator, basis
FIELDS = {
    'N03': [
        ('cpu', 'Xeon', 'Intel Xeon Silver 4210', 9, N03_CONFIG, '按 vinnana 项确定处理器料号。'),
        ('cpu_count', '2', '2', 9, N03_CONFIG, '双路，共 20 个物理核。'),
        ('dram_GB', '', '384', 9, N03_CONFIG, '整机 RAM 容量，条数未报。'),
        ('memory_type', '', 'DDR4', 9, N03_CONFIG, '频率 2400 MHz。'),
        ('cards', '4', '4', 9, N03_CONFIG, '四张 Quadro RTX 5000，各 16 GB。sanna 属于其他配置。'),
        ('psu_label', '', 'Delta Electronics DPS-2200AB-2', 9, N03_CONFIG, '硬件清单列明电源型号。'),
        ('factory_psu', '', '4', 12, N03_POWER, '出厂时四个电源提供冗余。'),
        ('rerun_psu', '', '2', 12, N03_POWER, '拆去两个后重跑 CPU、GPU 与混合负荷。'),
        ('psu', '', '', 12, N03_POWER, '表3原报 314.693 W 未标明对应出厂或拆电源的配置。约 40 W 为运行对照平均差异，未用于修正空闲。'),
        ('psu_W', '', '', 9, N03_CONFIG, '不从型号数字反推单电源额定功率。'),
        ('locator', 'PDF p11–12表3及p15和p19 vinnana',
         'PDF p9 §6.1，pp11–12 表1–3及表3后段，p15 和 p19 vinnana', 11, '§6.3 表1–3，印刷页 573–574',
         '表1与表2为负载结果。空闲功率仅取表3，未补充任何同步假设。'),
        ('details', 'vinnana，双 Xeon，4×Quadro RTX 5000 / Yokogawa 整机输入',
         'vinnana，双 Intel Xeon Silver 4210，384 GB DDR4 2400 MHz，4×Quadro RTX 5000 16 GB，Yokogawa 整机输入。出厂 4×Delta DPS-2200AB-2，另有 2 电源负载复测，表3未标空闲对应电源数。',
         9, '§6.1 与 p12 表3后段', '实测配置与出厂、复测的电源配置分别标记。'),
    ],
    'N09': [
        ('cpu', 'Xeon 8558', 'Intel Xeon Platinum 8558', 2, N09_CONFIG, '处理器为 8558，每颗 48 核。'),
        ('cpu_count', '2', '2', 2, N09_CONFIG, '服务器实装双路。'),
        ('dram_GB', '', '512', 2, N09_CONFIG, '整机 DDR5 内存，与每卡 96 GB GDDR7 分开。'),
        ('memory_type', '', 'DDR5', 2, N09_CONFIG, '内存条数未披露。'),
        ('cards', '2', '2', 2, N09_CONFIG, '两张 RTX PRO 6000 Blackwell Server Edition，各限功率 600 W。单卡任务仍保留第二张卡。'),
        ('installed_confirmed', 'unknown', 'yes', 2, N09_CONFIG, '论文明确实装两张 GPU，独立于任务分配张数和空闲功率折算。'),
        ('driver', '', '610.57', 2, N09_CONFIG, 'NVIDIA 驱动版本，另有 CUDA 13.3 和 vLLM 0.30.0。'),
        ('policy', '禁CPU深睡', '禁CPU深睡', 2, N09_CONFIG, '服务器已禁用 CPU 深度空闲状态，未指定具体 C-state 编号。'),
        ('psu', '', '4', 2, N09_POWER, '四个 80 PLUS Platinum 电源，未从效率估算推算额定功率。'),
        ('psu_label', '', '80 PLUS Platinum', 2, N09_POWER, '仅指效率等级，未给出电源完整型号。'),
        ('psu_W', '', '', 2, N09_POWER, '额定功率未确认。'),
        ('locator', 'p2–3 §III-A，audit/agent_server_idle.csv N09a',
         'PDF v2 p2 §II-A、§II-D，p3 §III-A 表 I 后正文，audit/resident.csv N09a', 3, N09_IDLE,
         '前后各 300 s，模型仍在内存中。1,245 W 与 61% 均来自正文，乘积仅为持模近似量。'),
        ('details', '2×Xeon 8558，2×RTX PRO 6000 Blackwell Server，Qwen3.8-27B TP2 / BMC/IPMI 含两卡',
         '双 Intel Xeon Platinum 8558，512 GB DDR5，实装 2×RTX PRO 6000 Blackwell Server Edition 96 GB，Qwen3.8-27B TP2，NVIDIA 610.57，禁 CPU 深睡，BMC/IPMI 含两卡。',
         2, '§II-A、§II-D，p3 §III-A', '硬件安装证据不确认裸空闲、就绪状态或同窗全卡差额。'),
    ],
}


def apply_updates(a):
    """Apply cited changes in place, preserving other rows and all power labels."""
    audit, changes = [], []
    for ref, fields in FIELDS.items():
        matches = [r for r in a if r.get('reference_id') == ref]
        if len(matches) != 1 or matches[0]['source_id'] != PAPER[ref][0]:
            raise ValueError(f'{ref}: expected one matching source')
        x = matches[0]
        update = {}
        for field, before, after, page, section, basis in fields:
            value = str(x.get(field, ''))
            if value not in (before, after):
                # Raw historical rows are processed before explicit confirmation fields.
                if not (field in ('installed_confirmed', 'policy') and field not in x):
                    raise ValueError(f'{ref}/{field}: pre-existing value requires review')
            if before != after or field not in x:
                update[field] = after
            source_id, version, link, retrieval, digest = PAPER[ref]
            audit.append(dict(
                reference_id=ref, field=field, old_value=before, new_value=after,
                change='保留未知' if not after else ('原值核实' if before == after else '补录或精化'),
                pdf_page=page, section=section, basis=basis, source_id=source_id,
                document=version, url=f'{link}#page={page}', pdf_retrieved_from=retrieval,
                pdf_sha256=digest, checked_date='2026-12-20', baseline=BASELINE,
            ))
        changes.append((x, update))
    for x, update in changes:
        x.update(update)
        if 'missing_N0' in x:
            x['missing_N0'] = ' '.join(strict_gaps(x))
    out('audit/hardware_revision.csv', audit)
    return a


def verify_sources():
    """Optional byte and page checks on the local PDFs used for this review."""
    import fitz
    paths = {'N03': R/'.runtime/hwrev/N03.pdf', 'N09': R/'evidence/raw/N09'}
    tokens = {
        ('N03', 1): ('CSIS240722023K',),
        ('N03', 9): ('vinnana', 'Silver 4210', '384 GB RAM', 'DDR4', '2400 MHz', 'DPS-2200AB-2'),
        ('N03', 11): ('Table 1.', 'Xception'),
        ('N03', 12): ('Table 2.', 'Table 3.', '314.693', '46.967', '50.255', '217.471',
                      '4 power supplies', 'removed 2 power supplies', '40 Watts'),
        ('N09', 1): ('2609.29707v2',),
        ('N09', 2): ('Platinum 8558', '512 GB', 'DDR5', '610.57', 'Deep CPU idle states are disabled',
                     'two NVIDIA RTX PRO 6000', 'four 80 PLUS Platinum'),
        ('N09', 3): ('1,245 W', '300 s', '61%'),
    }
    for ref, path in paths.items():
        if sha(path) != PAPER[ref][-1]:
            raise ValueError(f'{ref}: source fingerprint changed')
        with fitz.open('pdf', path.read_bytes()) as doc:
            for (item, page), words in tokens.items():
                if item == ref:
                    body = re.sub(r'\s+', ' ', doc[page-1].get_text().replace('-\n', ''))
                    for word in words:
                        if word not in body:
                            raise ValueError(f'{ref} p{page}: missing {word}')
    print('PASS source PDFs', len(paths), 'page checks', len(tokens))


if __name__ == '__main__':
    if '--sources' in sys.argv:
        verify_sources()
    records = read('evidence/observations.csv')
    initial = [row.copy() for row in records]
    apply_updates(records)
    for prev, row in zip(initial, records):
        if row['reference_id'] not in FIELDS:
            assert row == prev
        for field in ('N_b_W', 'G_b_W', 'C_b_W', 'state', 'grade', 'can_derive_B',
                      'can_use_N0', 'can_connect_gpu', 'B_method', 'estimate'):
            assert row[field] == prev[field], field
    n03, n09 = [next(x for x in records if x['reference_id'] == ref) for ref in FIELDS]
    assert (n03['factory_psu'], n03['rerun_psu'], n03['psu'], n03['psu_W']) == ('4', '2', '', '')
    assert n09['installed_confirmed'] == 'yes' and 'installed_confirmed' not in n09['missing_N0'].split()
    assert Decimal(n03['N_b_W']) - Decimal(n03['G_b_W']) == Decimal('264.438')
    assert Decimal(n09['N_b_W']) == Decimal('1245') * Decimal('0.61')
    print('PASS hardware records N03, N09. Revised in memory only. Audit regenerated.')
