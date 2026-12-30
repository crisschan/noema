"""Import shim: the spec directory `adapters/host-contract/` contains a hyphen, which is not a
valid Python identifier, so its modules are loaded under `adapters.host_contract`."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

_PKG = Path(__file__).with_name("host-contract")


def _load(module_name: str, filename: str):
    spec = importlib.util.spec_from_file_location(module_name, _PKG / filename)
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    return module


contract = _load("adapters.host_contract", "contract.py")
_EXPORT = ("CAPABILITY_AREA", "CAPABILITY_LEVELS", "CONDITIONAL", "CONDITIONAL_GATES", "ConformanceError", "HOST_ID",
           "MANIFEST_SCHEMA", "OPTIONAL", "REQUIRED", "SUPPORTED", "UNSUPPORTED", "UNVERIFIED", "Adapter",
           "manifest_is_qualified", "validate_manifest")
globals().update({name: getattr(contract, name) for name in _EXPORT})
conformance = _load("adapters.host_contract.conformance", "conformance.py")
run_conformance, certify, domain_acceptance = conformance.run_conformance, conformance.certify, conformance.domain_acceptance
