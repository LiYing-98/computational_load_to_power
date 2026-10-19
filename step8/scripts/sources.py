"""Byte-preserving source snapshots; write-once receipts with original checks."""
import csv
import hashlib
import json
from pathlib import Path
import shutil
import subprocess


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_hash(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def write_json(path, value, immutable=False):
    path = Path(path)
    data = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n'
    path.parent.mkdir(parents=True, exist_ok=True)
    if immutable and path.exists():
        if path.read_text(encoding='utf-8') != data:
            raise ValueError(f'immutable artifact differs: {path}')
        return
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(data, encoding='utf-8', newline='\n')
    temporary.replace(path)


def object_count(path):
    suffix = path.suffix.lower()
    if suffix == '.parquet':
        import pyarrow.parquet as pq
        return pq.ParquetFile(path).metadata.num_rows
    if suffix == '.json':
        value = json.loads(path.read_text(encoding='utf-8-sig'))
        return len(value) if isinstance(value, (dict, list)) else 1
    if suffix == '.csv':
        with path.open(encoding='utf-8-sig', newline='') as stream:
            return max(sum(1 for _ in csv.reader(stream)) - 1, 0)
    return None


def snapshot_sources(ctx, specification):
    manifest_path = ctx.output_path('01_data/06_manifests/source_manifest.json')
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        if manifest['specification_sha256'] != canonical_hash(specification):
            raise ValueError('source specification changed; explicit amendment required')
        verify_sources(ctx, manifest)
        return manifest
    entries = []
    seen = set()
    for item in specification:
        if item['id'] in seen:
            raise ValueError('duplicate source id')
        seen.add(item['id'])
        src = ctx.source_path(item['path'], item['role'])
        policy = item.get('policy', 'copied')
        if policy not in ('copied', 'referenced'):
            raise ValueError('invalid snapshot policy')
        entry = dict(item, sha256=sha256(src), bytes=src.stat().st_size,
                     file_type=src.suffix, object_count=object_count(src), policy=policy)
        if policy == 'copied':
            relative = '01_data/01_source_snapshot/' + item['path']
            dest = ctx.output_path(relative)
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.exists() and sha256(dest) != entry['sha256']:
                raise ValueError('existing snapshot hash mismatch')
            if not dest.exists():
                shutil.copyfile(src, dest)
            if sha256(dest) != entry['sha256']:
                raise ValueError('snapshot copy hash mismatch')
            entry['snapshot_path'] = relative
        else:
            entry['snapshot_path'] = None
        entries.append(entry)
    manifest = {'schema': 'canonical.sources.v1', 'network_reads': 0,
                'specification_sha256': canonical_hash(specification), 'sources': entries}
    manifest['content_sha256'] = canonical_hash(entries)
    verify_sources(ctx, manifest)
    write_json(manifest_path, manifest, immutable=True)
    csv_path = ctx.output_path('01_data/06_manifests/source_manifest.csv')
    fields = sorted({key for entry in entries for key in entry})
    with csv_path.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(entries)
    return manifest


def verify_sources(ctx, manifest):
    if manifest['content_sha256'] != canonical_hash(manifest['sources']):
        raise ValueError('source manifest content hash mismatch')
    for entry in manifest['sources']:
        src = ctx.source_path(entry['path'], entry['role'])
        if sha256(src) != entry['sha256']:
            raise ValueError(f'original source hash mismatch: {entry["id"]}')
        if entry['policy'] == 'copied':
            if sha256(ctx.output_path(entry['snapshot_path'])) != entry['sha256']:
                raise ValueError(f'snapshot hash mismatch: {entry["id"]}')


def resolve_source(ctx, manifest, source_id):
    entry = next(e for e in manifest['sources'] if e['id'] == source_id)
    path = (ctx.output_path(entry['snapshot_path']) if entry['snapshot_path']
            else ctx.source_path(entry['path'], entry['role']))
    if sha256(path) != entry['sha256']:
        raise ValueError(f'source hash mismatch at read: {source_id}')
    return path


def freeze_readonly(ctx, relative_paths):
    entries = []
    for name in sorted(set(relative_paths)):
        path = (ctx.repo_root / name).resolve()
        if not path.is_relative_to(ctx.repo_root) or path.relative_to(ctx.repo_root).parts[0] not in {
                f'step{i}' for i in range(1, 8)}:
            raise ValueError('readonly baseline path outside Step1–7')
        entries.append({'path': name, 'sha256': sha256(path), 'bytes': path.stat().st_size})
    receipt = {'files': entries, 'content_sha256': canonical_hash(entries)}
    write_json(ctx.output_path('12_reproducibility/readonly_baseline.json'), receipt, immutable=True)
    return receipt


def verify_readonly(ctx, receipt):
    if canonical_hash(receipt['files']) != receipt['content_sha256']:
        raise ValueError('readonly manifest changed')
    for entry in receipt['files']:
        path = (ctx.repo_root / entry['path']).resolve()
        if (not path.is_relative_to(ctx.repo_root) or not path.is_file()
                or sha256(path) != entry['sha256']):
            raise ValueError(f'readonly source changed or deleted: {entry["path"]}')


def evidence_bytes(ctx, item):
    source = ctx.source_path(item['path'], item['role'])
    if item.get('git_object'):
        revision = item.get('revision', '')
        if len(revision) != 40 or any(c not in '0123456789abcdef' for c in revision):
            raise ValueError('git evidence requires pinned full commit')
        return subprocess.check_output(['git', '-C', str(source), 'show',
                                        f'{revision}:{item["git_object"]}'])
    return source.read_bytes()


def snapshot_evidence(ctx, specification):
    """Add method evidence without replacing the already-frozen Task1 receipt."""
    dest_manifest = ctx.output_path('01_data/06_manifests/method_evidence_manifest.json')
    if dest_manifest.exists():
        existing = json.loads(dest_manifest.read_text(encoding='utf-8'))
        if existing['specification_sha256'] != canonical_hash(specification):
            raise ValueError('prefit evidence specification changed; amendment needed')
        verify_evidence(ctx, existing)
        return existing
    entries = []
    if len({i['id'] for i in specification}) != len(specification):
        raise ValueError('duplicate evidence id')
    for item in specification:
        data = evidence_bytes(ctx, item)
        digest = hashlib.sha256(data).hexdigest()
        relative = '01_data/01_source_snapshot/method_evidence/' + item['id'] + Path(item.get('git_object', item['path'])).suffix
        path = ctx.output_path(relative)
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and sha256(path) != digest:
            raise ValueError('existing method evidence hash mismatch')
        if not path.exists():
            path.write_bytes(data)
        entries.append(dict(item, snapshot_path=relative, sha256=digest, bytes=len(data),
                            policy='copied', file_type=path.suffix,
                            object_count=object_count(path)))
    manifest = {'schema': 'canonical.method-evidence.v1', 'sources': entries,
                'specification_sha256': canonical_hash(specification),
                'content_sha256': canonical_hash(entries)}
    verify_evidence(ctx, manifest)
    write_json(dest_manifest, manifest, immutable=True)
    fields = sorted({key for e in entries for key in e})
    with dest_manifest.with_suffix('.csv').open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(entries)
    return manifest


def verify_evidence(ctx, manifest):
    if canonical_hash(manifest['sources']) != manifest['content_sha256']:
        raise ValueError('method evidence manifest hash mismatch')
    for item in manifest['sources']:
        if hashlib.sha256(evidence_bytes(ctx, item)).hexdigest() != item['sha256']:
            raise ValueError('original method evidence hash mismatch')
        if sha256(ctx.output_path(item['snapshot_path'])) != item['sha256']:
            raise ValueError('method evidence snapshot hash mismatch')
