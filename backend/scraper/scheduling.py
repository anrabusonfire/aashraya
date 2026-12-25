"""Compatibility entry point: timed website schedules are disabled."""
from .intake import reconcile_additions

def tick():
    return reconcile_additions()
