def format_time(elapsed):
    minutes, milliseconds = divmod(round(elapsed * 1000), 60_000)
    seconds, milliseconds = divmod(milliseconds, 1000)
    return f"{minutes:02d}:{seconds:02d}.{milliseconds:03d}"


def parse_time(value):
    # The original database stored minutes, seconds and milliseconds separately.
    try:
        minutes, seconds, milliseconds = map(int, str(value).split(":"))
    except ValueError:
        return None
    if minutes >= 0 and 0 <= seconds < 60 and 0 <= milliseconds < 1000:
        return minutes * 60 + seconds + milliseconds / 1000
    return None
