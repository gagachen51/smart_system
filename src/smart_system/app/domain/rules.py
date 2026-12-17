"""Pure access rules for the course catalog."""

from .models import Role, Visibility


def can_view_course(role: Role, visibility: Visibility, is_member: bool) -> bool:
    """BR-11 and PR-02. Membership must match the account's role."""
    if role == Role.ADMIN:
        return True
    if role == Role.TEACHER:
        return is_member
    return role == Role.STUDENT and (is_member or visibility == Visibility.PUBLIC)
