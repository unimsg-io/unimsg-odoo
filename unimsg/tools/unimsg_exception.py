from odoo.tools import LazyTranslate

_lt = LazyTranslate(__name__)


class UnimsgError(Exception):
    """Error raised while talking to the unimsg Graph API.

    Attributes:
        failure_type: member of the ``failure_type`` selection of
            ``unimsg.message`` (or False).
        error_code: Graph error code (int) or False.
        error_message: raw message returned by the API.
        details: ``error.error_data.details`` returned by unimsg (a frozen
            reason such as ``recipient_unreachable``) or ''.
        retry_after: seconds from the ``Retry-After`` header or 0.
        http_status: HTTP status of the response or 0.
    """

    def __init__(
        self,
        message="",
        error_code=False,
        failure_type=False,
        details="",
        retry_after=0,
        http_status=0,
    ):
        self.failure_type = failure_type
        self.error_code = error_code
        self.error_message = message
        self.details = details or ""
        self.retry_after = retry_after or 0
        self.http_status = http_status or 0

        if error_code:
            formatted = f"{error_code}: {message}"
        elif failure_type == "account":
            formatted = _lt("The unimsg account is misconfigured.")
        elif failure_type == "network":
            formatted = _lt(
                "The unimsg Graph API could not be reached or the query was malformed."
            )
        elif message:
            formatted = message
        else:
            formatted = _lt("Unknown error when processing a unimsg request.")
        super().__init__(formatted)
