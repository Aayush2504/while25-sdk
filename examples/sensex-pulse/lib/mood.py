"""Vendored pure-Python helper.

`lib/` sits inside the installed plugin directory, which is under the workspace
and therefore already on sys.path — so this imports with no packaging step.
"""


def describe(change_pct: float) -> str:
    if change_pct > 1.0:
        return "strong"
    if change_pct > 0:
        return "firm"
    if change_pct == 0:
        return "flat"
    return "soft"
