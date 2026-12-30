"""Clean worker for acceptance. Disable the build module and estimator fitting."""
import importlib.abc
import runpy
import sys
import os
from .core import HERE,check


class NoBuild(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname=='step8.revision_2.build':
            raise ImportError('S8R2 training disconnected during acceptance')


def forbidden(*args,**kw):
    raise RuntimeError('fit not allowed during S8R2 acceptance')


def main():
    name=sys.argv[1]
    check(name in ('replay','scale','input_tests','independent','accuracy','predict','dependency'),'unknown worker')
    sys.meta_path.insert(0,NoBuild())
    os.environ['MPLCONFIGDIR']=str(HERE/'.runtime/mpl')
    from sklearn.pipeline import Pipeline
    from sklearn.compose import ColumnTransformer
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.impute import SimpleImputer
    from sklearn.preprocessing import OneHotEncoder
    from step8.scripts.engine import FeatureSelector,CatBoostCPU,_backend_packages
    _backend_packages()
    for cls in (Pipeline,ColumnTransformer,RandomForestRegressor,FeatureSelector,SimpleImputer,OneHotEncoder,CatBoostCPU):
        cls.fit=forbidden
        if hasattr(cls,'fit_transform'):
            cls.fit_transform=forbidden
    sys.argv=sys.argv[1:]
    runpy.run_module('step8.revision_2.'+name,run_name='__main__',alter_sys=True)


if __name__=='__main__':
    main()
