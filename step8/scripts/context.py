"""Filesystem authority is explicit; historical results are not data inputs."""
from dataclasses import dataclass
from pathlib import Path

METHOD_FILES = frozenset({
    'step7/config/algorithm_search_spaces_phase5.json',
    'step7/config/sampled_hyperparameter_candidates.json',
    'step7/config/feature_formulas_phase5.json',
    'step7/config/feature_hierarchy_phase5.json',
    'step7/config/target_strategies_phase5.json',
    'step7/reports/physics_feature_formulas_phase5.md',
    'step7/reports/feature_semantics_audit.md',
})


@dataclass(frozen=True)
class Context:
    repo_root: Path
    work_root: Path

    def __post_init__(self):
        object.__setattr__(self, 'repo_root', Path(self.repo_root).resolve())
        object.__setattr__(self, 'work_root', Path(self.work_root).resolve())
        if self.work_root != self.repo_root / 'step8':
            raise ValueError('work_root must be the explicitly authorized new step8')

    def output_path(self, name):
        path = (self.work_root / name).resolve()
        if not path.is_relative_to(self.work_root):
            raise ValueError(f'write outside new step8 refused: {name}')
        return path

    def source_path(self, name, role):
        path = (self.repo_root / name).resolve()
        if not path.is_relative_to(self.repo_root):
            raise ValueError('source escape refused')
        relative = path.relative_to(self.repo_root).as_posix()
        stage = relative.split('/')[0]
        if stage in {f'step{i}' for i in range(1, 7)}:
            return path
        if role == 'method_reference' and relative in METHOD_FILES:
            return path
        raise ValueError(f'source role refused: {relative}, {role}')

    def validate_initial_files(self, owned_paths):
        unknown = [p.relative_to(self.work_root).as_posix()
                   for p in self.work_root.rglob('*') if p.is_file()
                   and '.runtime' not in p.relative_to(self.work_root).parts
                   and p.relative_to(self.work_root).as_posix() not in owned_paths]
        if unknown:
            raise ValueError(f'unknown existing files refused: {unknown[:10]}')
