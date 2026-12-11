#!/usr/bin/env bash
# Sourced on Carbon Slurm node2 after preparing the local runtime.
env_prefix="$root/env_mysr"
export PATH="$env_prefix/bin:$PATH"
export JULIA_PROJECT="$env_prefix/share/mysr-r9/julia_project"
export PYTHON_JULIACALL_PROJECT="$JULIA_PROJECT" PYTHON_JULIAPKG_PROJECT="$JULIA_PROJECT"
export PYTHON_JULIACALL_EXE="$env_prefix/opt/julia-1.10.3/bin/julia"
export JULIA_PYTHONCALL_EXE="$env_prefix/bin/python" JULIA_CONDAPKG_BACKEND=Null
export JULIA_DEPOT_PATH="$env_prefix/julia_depot" JULIA_LOAD_PATH='@:@stdlib'
export JULIA_PKG_OFFLINE=true JULIA_PKG_PRECOMPILE_AUTO=0 JULIA_CPU_TARGET=generic
export JULIA_NUM_THREADS=1 PYTHON_JULIACALL_THREADS=1 JULIA_NUM_PRECOMPILE_TASKS=1
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 PYTHON_JULIACALL_HANDLE_SIGNALS=yes
export PYTHONPATH="$root/adapter:$root/launcher"
export MYSR_CORE_ROOT="$env_prefix/share/mysr-r9/MySRCore.jl"
export MYSR_FRONTEND_ROOT="$env_prefix/lib/python3.11/site-packages"
export TMPDIR="$root/tmp"
