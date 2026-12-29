"""Raised by a ticket control that blocks a run."""


class ControlRejected(Exception):
    def __init__(self, control, reason, message, proposal=None):
        super().__init__(message)
        self.control = control
        self.reason = reason
        self.message = message
        # The blocked values, if a proposal was blocked rather than the request itself.
        self.proposal = proposal
