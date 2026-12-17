"""Errors AgentShield raises on purpose. Their messages are written to be shown to the user as they are."""


class AgentShieldError(Exception):
    """Base class: a failure we expected and can explain in one line."""
