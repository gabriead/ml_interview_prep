from __future__ import annotations


def clamp_01(value: float) -> float:
    return max(0.0, min(1.0, value))


def bkt_update(
    p_know: float,
    observation_correct: bool,
    p_slip: float,
    p_guess: float,
    p_transit: float,
) -> float:
    """Update p(know) using classic Bayesian Knowledge Tracing."""
    p_know = clamp_01(p_know)
    p_slip = clamp_01(p_slip)
    p_guess = clamp_01(p_guess)
    p_transit = clamp_01(p_transit)

    if observation_correct:
        numerator = p_know * (1.0 - p_slip)
        denominator = numerator + (1.0 - p_know) * p_guess
    else:
        numerator = p_know * p_slip
        denominator = numerator + (1.0 - p_know) * (1.0 - p_guess)

    posterior = numerator / denominator if denominator else p_know
    next_p_know = posterior + (1.0 - posterior) * p_transit
    return clamp_01(next_p_know)
