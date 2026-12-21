# Optional development template. Not deployed automatically.
def require_columns(df, expected):
    missing = set(expected) - set(df.columns)
    if missing:
        raise ValueError("Missing columns: " + ", ".join(sorted(missing)))
