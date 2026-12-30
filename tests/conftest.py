import os

# Before Numba is imported: the tests compare 1 thread with 12, also on smaller machines.
os.environ.setdefault("NUMBA_NUM_THREADS", "12")

import numba

if "PYTEST_XDIST_WORKER" in os.environ:
    # Several programs share the computer. Loops that wait for each other cost more time than they
    # save there. Tests that compare numbers of threads still ask for theirs.
    numba.set_num_threads(1)
