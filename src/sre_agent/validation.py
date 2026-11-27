from pydantic import ValidationError


def format_validation_error(err: ValidationError) -> str:
    """One line per problem, field path first, so it can be fed back to the model."""
    return "; ".join(
        f"{'.'.join(str(p) for p in e['loc']) or '(root)'}: {e['msg']}" for e in err.errors()
    )
