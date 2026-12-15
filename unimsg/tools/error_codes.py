"""Map unimsg Graph error codes to message states.

The enterprise ``whatsapp`` module keeps two flat code sets (retryable and
bounced). They are wrong for unimsg: a failed status callback *always* carries
``131026`` and the real reason travels in ``error.error_data.details``. This
module classifies on ``(code, details)`` instead.
"""

from typing import NamedTuple

MAX_AUTOMATIC_ATTEMPTS = 3


class Classification(NamedTuple):
    """Outcome of an API error.

    Attributes:
        failure_type: value for ``unimsg.message.failure_type``.
        state: resulting message state (``error``, ``bounced``, ``cancel`` or
            ``outgoing`` when the send is retried automatically).
        retry: whether a later retry can succeed without a human fix.
    """

    failure_type: str
    state: str
    retry: bool


# Reasons carried in ``error_data.details`` of a ``131026`` failure.
DETAILS_CLASSIFICATION = {
    "recipient_unreachable": Classification("phone_invalid", "bounced", False),
    # the number has no account on this channel (e.g. a phone that is not on Bale)
    "recipient_not_on_platform": Classification("phone_invalid", "bounced", False),
    "expired": Classification("outdated_channel", "cancel", False),
    "cold_cap_reached": Classification("rate_limited", "outgoing", True),
    "channel_restricted": Classification("channel_restricted", "error", False),
    "channel_unavailable": Classification("account", "error", True),
    "media_blocked": Classification("media", "error", False),
}

CODE_CLASSIFICATION = {
    190: Classification("account", "error", False),
    10: Classification("account", "error", False),
    131031: Classification("account", "error", False),
    133010: Classification("account", "error", True),
    131016: Classification("network", "outgoing", True),
    130429: Classification("rate_limited", "outgoing", True),
    131048: Classification("rate_limited", "outgoing", True),
    131056: Classification("rate_limited", "outgoing", True),
    80008: Classification("rate_limited", "outgoing", True),
    131047: Classification("outdated_channel", "cancel", False),
    131050: Classification("blacklisted", "error", False),
    131051: Classification("unsupported_type", "error", False),
    131052: Classification("media", "error", False),
    131053: Classification("media", "error", False),
    131008: Classification("unknown", "error", False),
    131009: Classification("phone_invalid", "error", False),
    131021: Classification("phone_invalid", "error", False),
    100: Classification("unknown", "error", False),
    132000: Classification("template", "error", False),
    132001: Classification("template", "error", False),
    132012: Classification("template", "error", False),
    131000: Classification("unknown", "error", False),
}


def classify(code, details: str = "") -> Classification:
    """Classify an API error.

    Args:
        code: Graph error code (int or numeric string) or a falsy value.
        details: ``error_data.details`` returned by unimsg, if any.

    Returns:
        The :class:`Classification` to apply to the message.
    """
    try:
        code = int(code)
    except (TypeError, ValueError):
        code = 0
    if code == 131026:
        return DETAILS_CLASSIFICATION.get(
            details or "", Classification("unknown", "error", False)
        )
    if code in CODE_CLASSIFICATION:
        return CODE_CLASSIFICATION[code]
    if not code:
        return Classification("unknown", "error", False)
    return Classification("unimsg_unrecoverable", "error", False)
