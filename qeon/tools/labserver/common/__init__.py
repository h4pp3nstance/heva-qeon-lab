"""Shared runtime helpers for the labserver package.

Houses the five former top-level tool modules (assets, codec_peer,
fixture_peer, item_container, lab_startup) so labserver code imports
them as relatives (``.common.*``) instead of relying on sys.path
side effects from the package ``__init__``.
"""
