"""Negotiated static registry; extensions register schemas/modules, never shell commands."""

from inspection_contracts.core_bridge import DESCRIPTORS, TESTS


def negotiate(remote, requested):
    advertised = {item.code: item for item in remote}
    if len(advertised) != len(remote):
        raise ValueError("DUPLICATE_CAPABILITY")
    for code in requested:
        if code not in TESTS or advertised.get(code) != TESTS[code]:
            raise ValueError("CAPABILITY_MISMATCH")
    return tuple(TESTS[code] for code in requested)


def descriptors():
    return tuple(DESCRIPTORS)
