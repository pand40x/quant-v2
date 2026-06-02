"""Data Health — read-only freshness/coverage/schema/PIT health of every source.

One-way dependency: this module reads the rest of the system (registry mirrors
strategy feeds + universe), nothing imports it. Mongo only in repository.py;
checks.py is pure (DB-free testable); service.py aggregates.
"""
