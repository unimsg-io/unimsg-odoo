import re

from odoo.addons.phone_validation.tools import phone_validation

_DIGITS_TRANSLATION = str.maketrans(
    "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩",
    "01234567890123456789",
)


def normalize_digits(value):
    """Convert Persian and Arabic-Indic digits to ASCII digits.

    Args:
        value: any string (or falsy value, returned unchanged).

    Returns:
        The string with ASCII digits.
    """
    if not value:
        return value
    return str(value).translate(_DIGITS_TRANSLATION)


def unimsg_phone_format(
    record,
    fname=False,
    number=False,
    country=None,
    force_format="INTERNATIONAL",
    raise_exception=True,
):
    """Format a phone number, with a ``WHATSAPP`` pseudo format.

    The ``WHATSAPP`` format is ``{country_code}{national_number}`` with leading
    zeros preserved (``39`` + ``0`` + ``0212345`` for Italian numbers).

    Args:
        record: record used to find the number and/or the country.
        fname: field holding the number (``record`` must be a singleton).
        number: number to format; when given ``fname`` is ignored.
        country: ``res.country`` used for parsing; defaults to the country of
            the record, then of the company.
        force_format: ``E164``, ``INTERNATIONAL``, ``NATIONAL``, ``RFC3966`` or
            ``WHATSAPP``.
        raise_exception: raise instead of returning False when parsing fails.

    Returns:
        The formatted number or False.
    """
    if not number and record and fname:
        record.ensure_one()
        number = record[fname]
    if not number:
        return False
    number = normalize_digits(number)

    if not country and record:
        country = record._phone_get_country().get(record.id)
    if not country:
        country = record.env.company.country_id

    try:
        formatted = phone_validation.phone_format(
            number,
            country.code,
            country.phone_code,
            force_format=force_format if force_format != "WHATSAPP" else "E164",
            raise_exception=True,
        )
    except Exception:  # noqa: BLE001 - parsing errors vary, handled below
        if raise_exception:
            raise
        formatted = False

    if formatted and force_format == "WHATSAPP":
        try:
            parsed = phone_validation.phone_parse(formatted, country.code)
        except Exception:  # noqa: BLE001
            if raise_exception:
                raise
            return False
        zeros = ""
        if parsed.italian_leading_zero:
            zeros = "0"
            if parsed.number_of_leading_zeros:
                zeros = "0" * parsed.number_of_leading_zeros
        return f"{parsed.country_code}{zeros}{parsed.national_number}"
    return formatted


def unimsg_phone_format_for_blacklist(number):
    """Convert a WhatsApp-style number to the ``phone.blacklist`` format.

    Args:
        number: ``{country_code}{national_number}`` or an E.164 number.

    Returns:
        The E.164 number (leading ``+``) or False.
    """
    if not number:
        return False
    if str(number).startswith("+"):
        return number
    return f"+{number}"


def identifier_kind(platform: str, raw: str) -> str:
    """Guess what kind of identifier an inbound ``from`` value is.

    Args:
        platform: unimsg platform key (``whatsapp``, ``telegram``...).
        raw: the identifier as received.

    Returns:
        ``phone`` when the value looks like a phone number on a platform that
        addresses by phone, ``user_id`` for other numeric ids, else
        ``username``.
    """
    raw = (raw or "").strip()
    digits = re.sub(r"[\s+()\-]", "", normalize_digits(raw))
    if platform == "whatsapp":
        return "phone" if digits.isdigit() else "username"
    if platform == "bale":
        # unimsg reports the customer's phone (digits only) as ``from``/``wa_id``
        # on Bale, and replies must be addressed to it.
        if digits.isdigit():
            return "phone"
        return "username"
    if platform in ("telegram", "rubika"):
        # numeric ids and phones look alike: only an explicit ``+`` makes it a
        # phone, the identity record is the source of truth otherwise.
        # [VERIFY] whether these channels also report phones in wa_id.
        if raw.startswith("+") and digits.isdigit():
            return "phone"
        return "user_id" if digits.isdigit() else "username"
    return "username"
