"""Load config/default.yaml and merge a variant file on top.

Usage:
    cfg = load_config("config/default.yaml", "config/variants/B4.yaml")
    cfg["guard"]["hold_time_s"]

Rule: modules never hard-code constants; they read cfg[...].
"""
import copy
import os

import yaml

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def deep_merge(base, override):
    out = copy.deepcopy(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def _read(path):
    if not os.path.isabs(path):
        path = os.path.join(REPO, path)
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_config(default_path="config/default.yaml", variant_path=None, extra=None):
    cfg = _read(default_path)
    if variant_path:
        cfg = deep_merge(cfg, _read(variant_path))
    if extra:
        cfg = deep_merge(cfg, extra)
    return cfg


def variant_file(variant):
    return os.path.join(REPO, "config", "variants", f"{variant}.yaml")


def load_variant(variant, extra=None):
    return load_config("config/default.yaml", variant_file(variant), extra)


def save_config(cfg, path):
    with open(path, "w", encoding="utf-8") as f:
        yaml.safe_dump(cfg, f, sort_keys=False, allow_unicode=True)
