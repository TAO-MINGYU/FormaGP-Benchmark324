#!/usr/bin/env bash
# Use the archived 0.3.1 release installed on this node.
env_prefix=$(readlink -f "$root/env_formagp")
export PATH="$env_prefix/bin:$PATH"
export JULIA_PROJECT="$env_prefix/share/mysr-031/julia"
export PYTHON_JULIACALL_PROJECT="$JULIA_PROJECT" PYTHON_JULIAPKG_PROJECT="$JULIA_PROJECT"
export PYTHON_JULIACALL_EXE="$env_prefix/opt/julia-1.10.3/bin/julia"
export JULIA_PYTHONCALL_EXE="$env_prefix/bin/python" JULIA_CONDAPKG_BACKEND=Null
export JULIA_DEPOT_PATH="$env_prefix/julia_depot" JULIA_LOAD_PATH='@:@stdlib'
export JULIA_PKG_OFFLINE=true JULIA_PKG_PRECOMPILE_AUTO=0 JULIA_CPU_TARGET=generic
export JULIA_NUM_THREADS=1 PYTHON_JULIACALL_THREADS=1 JULIA_NUM_PRECOMPILE_TASKS=1
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 PYTHON_JULIACALL_HANDLE_SIGNALS=yes
export PYTHONPATH="$root/adapter:$root/launcher"
export MYSR_CORE_ROOT="$env_prefix/share/mysr-031/core"
export MYSR_FRONTEND_ROOT="$env_prefix/lib/python3.11/site-packages"
export TMPDIR="$root/tmp"
