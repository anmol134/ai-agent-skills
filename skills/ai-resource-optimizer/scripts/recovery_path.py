"""Bounded recovery/dependency planner. Trusted host executes, journals, and attests results."""
import re

NAME = re.compile(r"[A-Za-z0-9_.-]{1,80}", re.ASCII)
MAX_STEPS = 64
MAX_OPTIONS = 8
MAX_TOKENS = 10**12
# Use a different pre-reviewed path, not a blind repetition. Permission and
# accounting failures pause the affected step; alternatives cannot bypass them.
RECOVERABLE = frozenset(("validation_failed", "timeout", "unavailable"))
OUTCOMES = RECOVERABLE | {"verified", "permission_denied", "unknown"}


def _name(value):
    return type(value) is str and NAME.fullmatch(value) is not None


def _amount(value):
    return type(value) is int and 0 <= value <= MAX_TOKENS


def _plan(steps):
    if type(steps) is not list or not 1 <= len(steps) <= MAX_STEPS:
        raise ValueError("invalid recovery scope")
    plan, seen_options = {}, set()
    for row in steps:
        if type(row) is not dict or set(row) != {"id", "depends", "options"}:
            raise ValueError("invalid recovery step")
        ident, deps, options = row["id"], row["depends"], row["options"]
        if (not _name(ident) or ident in plan or type(deps) is not list or len(deps) > MAX_STEPS
                or any(not _name(d) for d in deps) or len(set(deps)) != len(deps)
                or type(options) is not list or not 1 <= len(options) <= MAX_OPTIONS):
            raise ValueError("invalid recovery step or dependencies")
        # Topological order is explicit. This rejects cycles and missing edges.
        if any(d not in plan for d in deps):
            raise ValueError("parents must appear before dependants")
        admitted = {}
        for opt in options:
            if (type(opt) is not dict or set(opt) != {"id", "token_cap"} or not _name(opt["id"])
                    or opt["id"] in seen_options or not _amount(opt["token_cap"])):
                raise ValueError("invalid or duplicate recovery strategy")
            seen_options.add(opt["id"])
            admitted[opt["id"]] = opt["token_cap"]
        plan[ident] = (deps, admitted)
    return plan


def next_step(steps, observations, *, token_budget):
    """Choose one remaining approved strategy, or describe why the job is held.

    Inputs must come from the trusted host's frozen recipe and durable ledger.
    Every strategy for a step must use the same verifier and output contract.
    The host must enforce the spend cap and claim a strategy before dispatch.
    """
    plan = _plan(steps)
    if not _amount(token_budget) or type(observations) is not list or len(observations) > MAX_STEPS * MAX_OPTIONS:
        raise ValueError("invalid budget or recovery history")
    measured, unknown = 0, False
    used, finished, paused = set(), set(), {}
    pending = False
    for row in observations:
        if (type(row) is not dict or set(row) != {"step", "option", "outcome", "tokens"}
                or not _name(row["step"]) or not _name(row["option"])
                or type(row["outcome"]) is not str or row["outcome"] not in OUTCOMES | {"in_progress"}
                or not (row["tokens"] is None or _amount(row["tokens"]))):
            raise ValueError("invalid recovery observation")
        step, opt, outcome, tokens = (row[k] for k in ("step", "option", "outcome", "tokens"))
        if (step not in plan or opt not in plan[step][1] or opt in used or step in finished or step in paused
                or any(d not in finished for d in plan[step][0])):
            raise ValueError("observation exceeds the recipe")
        if outcome == "in_progress":
            if pending or row is not observations[-1] or tokens is not None:
                raise ValueError("invalid pending claim")
            pending = True
        used.add(opt)
        unknown |= tokens is None
        if tokens is not None:
            measured += tokens
            if tokens > plan[step][1][opt]:
                paused[step] = "attempt_spend_exceeded"
        if outcome == "verified" and step not in paused:
            finished.add(step)
        if outcome in ("permission_denied", "unknown"):
            paused.setdefault(step, outcome)
    out = {"finished": sorted(finished), "remaining_tokens": None if unknown else max(0, token_budget - measured),
           "attempts": len(observations)}
    if pending:
        return dict(out, action="hold", reason="resolve_pending_claim")
    if measured > token_budget:
        return dict(out, action="hold", reason="total_spend_exceeded")
    if len(finished) == len(plan):
        return dict(out, action="complete")
    blocked = {}
    for step, (deps, options) in plan.items():
        if step in finished:
            continue
        if step in paused:
            blocked[step] = paused[step]
            continue
        if any(d not in finished for d in deps):
            blocked[step] = "prerequisite_not_verified"
            continue
        for option, cap in options.items():
            if option not in used and (cap == 0 or not unknown and cap <= token_budget - measured):
                return dict(out, action="dispatch_candidate", step=step, option=option, token_cap=cap,
                            host_enforcement_required=True)
        blocked[step] = "no_authorized_strategy_left" if set(options) <= used else "budget_or_usage_unknown"
    return dict(out, action="hold", reason="no_admissible_work", blocked=blocked)

