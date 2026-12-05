"""Errors of the elements package."""


class ElementListError(ValueError):
    """Return the list of elements is not well formed."""


class ChangedPathsError(RuntimeError):
    """Return the changed paths could not be collected."""
