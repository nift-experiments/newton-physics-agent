#!/usr/bin/env python3
"""Precompile imported Warp modules in parallel into the active Warp kernel cache.

This compiles the same kernels the executable tutorials need, but fans module
compilation across worker threads instead of waiting for lazy module loads.
It is an execution-stage optimisation only: no outputs or scientific values
are cached or substituted, and the pipeline remains empty-cache reproducible.
"""
import os, time
import warp as wp
import newton
import newton.examples
import newton.usd
import newton.utils
from newton.solvers import SolverXPBD, SolverMuJoCo
import newton.ik as ik
from warp._src.context import user_modules

def main():
    jobs = max(1, int(os.environ.get('WARP_PRELOAD', '8')))
    wp.config.load_module_max_workers = jobs
    t0 = time.perf_counter()
    wp.force_load(device='cpu', max_workers=jobs)
    print({'ok': True, 'modules': len(user_modules), 'workers': jobs,
           'seconds': round(time.perf_counter() - t0, 3)})

if __name__ == '__main__':
    main()
