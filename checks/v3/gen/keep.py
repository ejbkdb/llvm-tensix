#!/usr/bin/env python3
"""Runs checks/v3/run.py and keeps its work folder: keep.py <new folder> <arguments of run.py...>

The folder then holds, for each program, ref/ and test/ with <name>.raw.o (the object) and <name>.out (three tiles read back), and
in/<name> (three tiles written). run.py deletes them; the mask model and the fuzzer need them for passing programs too.
A --keep option in run.py would replace this file; it is requested from H0.
"""
import os, runpy, shutil, sys

RUN = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + '/run.py'
folder, remove = os.path.abspath(sys.argv[1]), shutil.rmtree


def keep(path, *args, **kw):
    if os.path.basename(str(path)).startswith('v3-') and not os.path.exists(folder):
        shutil.move(path, folder)
    else:
        remove(path, *args, **kw)


shutil.rmtree = keep
sys.argv = [RUN] + sys.argv[2:]
sys.path.insert(0, os.path.dirname(RUN))
runpy.run_path(RUN, run_name='__main__')
