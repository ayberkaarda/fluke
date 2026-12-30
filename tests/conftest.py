import os

# Before Numba is imported: the tests compare 1 thread with 12, also on smaller machines.
os.environ.setdefault("NUMBA_NUM_THREADS", "12")
