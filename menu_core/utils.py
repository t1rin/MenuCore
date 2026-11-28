from secrets import token_urlsafe


def get_token(length: int) -> str:
    return token_urlsafe(length)[:length]
