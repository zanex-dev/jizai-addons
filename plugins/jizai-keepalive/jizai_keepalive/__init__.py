"""Idle policy and optional browser skill. The host owns timers and connections."""
import math


def plan(*, quiet_s: float, busy: bool, misses: int) -> dict:
    """quiet_s starts at the last response, or at the first missed probe."""
    if (type(quiet_s) not in (int, float) or quiet_s < 0
            or (type(quiet_s) is float and not math.isfinite(quiet_s))
            or type(busy) is not bool or type(misses) is not int or misses < 0):
        raise ValueError("Invalid keepalive sample")
    if misses >= 2:
        return dict(action="stop", after_s=0, timeout_s=0)
    remaining = (5 if misses else 30) - quiet_s
    if busy or remaining > 0:
        return dict(action="wait", after_s=1 if busy else remaining, timeout_s=0)
    return dict(action="probe", after_s=0, timeout_s=5)


def browser_skill() -> str:
    """Read the packaged workflow only on explicit request."""
    from importlib.resources import files

    return files(__package__).joinpath("skills", "jizai-browser", "SKILL.md").read_text(encoding="utf-8")


class Keepalive:
    name = "connection_keepalive"

    def setup(self, ctx):
        ctx.register_command("connection.keepalive.plan", plan)
        ctx.register_command("connection.keepalive.browser_skill", browser_skill)


def create_plugin():
    return Keepalive()
