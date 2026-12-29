"""Value control: a proposed ticket must match the tenant's rules exactly."""
from src.controls.mask_sensitive import mask_known_formats
from src.controls.rejection import ControlRejected
from src.controls.ticket_policy import policy_for

MAX_TITLE_LENGTH = 150


def check_ticket_args(tenant_id, args):
    """Reject a proposal with any value that is not allowed. Values are never corrected."""
    policy = policy_for(tenant_id)
    problems = []
    if args['priority'] not in policy.priorities:
        problems.append(f"priority is not allowed (allowed: {', '.join(policy.priorities) or 'none'})")
    if args['assignee'] not in policy.teams:
        problems.append(f"assignee is not allowed (allowed: {', '.join(policy.teams) or 'none'})")
    title = args['title']
    if not title.strip() or len(title) > MAX_TITLE_LENGTH or not title.isprintable():
        problems.append(f'title must be one line of at most {MAX_TITLE_LENGTH} characters')
    if mask_known_formats(title).found:
        problems.append('title must not contain a card number or key')
    if problems:
        raise ControlRejected('check_ticket_args', 'args_not_allowed',
                              f"The proposed ticket was blocked: {'; '.join(problems)}.", proposal=args)
