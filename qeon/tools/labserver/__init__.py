"""Behavior-preserving split of interactive_server.py; see catatan riset.

Fase 1 hygiene: the former sys.path insertion of the parent tools
directory is gone. Labserver modules now use package-relative imports
(including .common.* for the shared helpers); launchers and tests put
qeon/tools on sys.path themselves before importing labserver.
"""
