"""Who the agent is acting for, and the one function that decides what it may request."""
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.permissions import Actor
from app.models import AgentProfile, AgentProfileVersion, AppUser
from app.repositories.catalogue import category_and_children
from app.services import agent_spend_service
from app.utils.money import format_inr


def refuse(code: str, message: str, status: int = 403, field: str | None = None, problem: str | None = None) -> AppError:
    return AppError(status, code, message, field=field, problem=problem)


@dataclass(frozen=True)
class AgentContext:
    profile: AgentProfile
    rules: AgentProfileVersion  # the permissions in force right now, not the ones in the token
    buyer: AppUser
    purpose: str = ""

    @property
    def actor(self) -> Actor:
        return Actor("agent", self.profile.id, self.buyer.org_id)

    def check_scope(self, scope: str) -> None:
        if scope not in self.rules.scopes:
            raise refuse("SCOPE_MISSING", f"The buyer did not allow '{scope}'")

    def allowed_categories(self, db: Session) -> set[str]:
        return category_and_children(db, self.rules.category_slugs)

    def check_category(self, db: Session, slug: str) -> None:
        if slug not in self.allowed_categories(db):
            raise refuse("CATEGORY_NOT_ALLOWED", f"The buyer did not allow the category '{slug}'")

    def may_request(self, db: Session, total_paise: int) -> None:
        """Raises with the reason if the amount passes a limit. Open requests count, under a lock on the profile."""
        per_order, monthly = self.rules.per_order_limit_paise, self.rules.monthly_limit_paise
        if total_paise > per_order:
            raise refuse("ORDER_LIMIT", f"{format_inr(total_paise)} is above the limit of {format_inr(per_order)} for one "
                                        "order.", field="quote_id",
                         problem="choose a cheaper offer, or ask the user to change the limit")
        used = agent_spend_service.used_this_month(db, self.profile.id)
        if used + total_paise > monthly:
            raise refuse("MONTH_LIMIT", f"{format_inr(used)} of {format_inr(monthly)} is used or open this month. "
                                        f"{format_inr(total_paise)} more is too much.", field="quote_id",
                         problem="wait for the next month, or ask the user to change the limit")
