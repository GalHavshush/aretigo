"""Which classes a member may see. Groups started as labels; from here a member only sees the
classes made for them, so a studio can keep a Kids class away from the adults. Coaches and owners
see every class."""

from sqlalchemy import Select, or_, select

from app.deps import TenantContext
from app.models import ClassSession, ClassTypeGroup, Participant, Rsvp


def only_what_a_member_may_see[Q: Select](query: Q, ctx: TenantContext) -> Q:
    """Narrows a query on `ClassSession` to what this caller may see. Staff: unchanged. A member
    sees a class when any of these holds:

    - its class type has no groups (it is for everyone);
    - its class type is for the member's own group;
    - the member already has an RSVP or attendance row for it. This keeps history, and a booking
      made before the member changed groups, so what they did never disappears.
    """
    if ctx.role != "member":
        return query
    me = (Participant.tenant_id == ctx.tenant_id) & (Participant.user_id == ctx.user.id)
    # `correlate(ClassSession)`: the class is the outer query's row; everything else is inside.
    for_everyone = ~(
        select(ClassTypeGroup.group_id)
        .where(ClassTypeGroup.class_type_id == ClassSession.class_type_id)
        .correlate(ClassSession)
        .exists()
    )
    for_my_group = (
        select(ClassTypeGroup.group_id)
        .join(Participant, Participant.group_id == ClassTypeGroup.group_id)
        .where(ClassTypeGroup.class_type_id == ClassSession.class_type_id, me)
        .correlate(ClassSession)
        .exists()
    )
    already_mine = (
        select(Rsvp.session_id)
        .join(Participant, Participant.id == Rsvp.participant_id)
        .where(Rsvp.session_id == ClassSession.id, me)
        .correlate(ClassSession)
        .exists()
    )
    return query.where(or_(for_everyone, for_my_group, already_mine))
