from secrets import token_urlsafe


def get_token(length: int) -> str:
    return token_urlsafe(length)[:length]


def format(text: str, **data: Any) -> str:
    try:
        return text.format(**data)
    except KeyError:
        return text
