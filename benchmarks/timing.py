# SPDX-License-Identifier: GPL-2.0-or-later
"""Timing conventions shared by the batch benchmarks."""

import resource
from time import process_time


def cpu_seconds():
    """Include finished native helpers as well as the Python process."""
    children = resource.getrusage(resource.RUSAGE_CHILDREN)
    return process_time() + children.ru_utime + children.ru_stime


def run_order(variants, cycles):
    """Start each variant in every position and repeat each order in reverse."""
    sequences = []
    for i in range(len(variants)):
        rotation = variants[i:] + variants[:i]
        sequences.extend((rotation, rotation[::-1]))
    return sequences * cycles
