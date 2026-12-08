"""Décorateurs d'accès au cadre applicatif authentifié."""

from collections.abc import Callable
from dataclasses import dataclass
from functools import wraps
from typing import Any, TypeVar, cast

from allauth.account.models import EmailAddress
from allauth.mfa.utils import is_mfa_enabled
from django.conf import settings
from django.contrib.auth.views import redirect_to_login
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect

from .models import Membership, Organization
from .selectors import active_memberships_for, membership_for_public_id

View = TypeVar("View", bound=Callable[..., HttpResponse])
DEVELOPER_PREVIEW_SESSION_KEY = "developer_preview"
SAFE_PREVIEW_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


@dataclass(frozen=True)
class DeveloperPreviewMembership:
    """Rôle de présentation sans adhésion persistée à une organisation."""

    role: str

    def get_role_display(self) -> str:
        return dict(Membership.Role.choices).get(self.role, self.role)


def platform_admin_required[ProtectedView: Callable[..., HttpResponse]](
    view: ProtectedView,
) -> ProtectedView:
    """Exige une identité MFA autorisée à administrer la plateforme."""

    @wraps(view)
    def wrapped(request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if not request.user.is_staff:
            return redirect("permission-denied")
        if not EmailAddress.objects.filter(
            user=request.user, email=request.user.email, verified=True
        ).exists():
            return redirect("account_email_verification_sent")
        if not is_mfa_enabled(request.user):
            return redirect("mfa_activate_totp")
        return view(request, *args, **kwargs)

    return cast(ProtectedView, wrapped)


def app_access_required(*, roles: tuple[str, ...] = ()) -> Callable[[View], View]:
    """Exige compte vérifié, MFA et adhésion dans l'organisation active."""

    def decorator(view: View) -> View:
        @wraps(view)
        def wrapped(request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if request.user.is_superuser:
                developer_context = _developer_preview_context(request)
                if developer_context is None:
                    return redirect("accounts:platform-dashboard")
                preview_writable = settings.DEVELOPER_PREVIEW_WRITE_ENABLED
                if request.method not in SAFE_PREVIEW_METHODS and not preview_writable:
                    return redirect("permission-denied")
                organization, membership = developer_context
                if roles and membership.role not in roles:
                    return redirect("permission-denied")
                request.organization = organization  # type: ignore[attr-defined]
                request.membership = membership  # type: ignore[attr-defined]
                request.developer_preview = True  # type: ignore[attr-defined]
                request.developer_preview_writable = preview_writable  # type: ignore[attr-defined]
                return view(request, *args, **kwargs)
            if not EmailAddress.objects.filter(
                user=request.user, email=request.user.email, verified=True
            ).exists():
                return redirect("account_email_verification_sent")
            if not is_mfa_enabled(request.user):
                return redirect("mfa_activate_totp")

            membership = _active_membership(request)
            if membership is None:
                memberships = active_memberships_for(request.user)
                if not memberships.exists():
                    return redirect("accounts:no-membership")
                if memberships.count() == 1:
                    membership = memberships.get()
                    request.session["active_organization"] = str(
                        membership.organization.public_id
                    )
                else:
                    return redirect("accounts:organization-select")
            if roles and membership.role not in roles:
                return redirect("permission-denied")

            request.organization = membership.organization  # type: ignore[attr-defined]
            request.membership = membership  # type: ignore[attr-defined]
            request.developer_preview = False  # type: ignore[attr-defined]
            request.developer_preview_writable = False  # type: ignore[attr-defined]
            return view(request, *args, **kwargs)

        return cast(View, wrapped)

    return decorator


def _active_membership(request: HttpRequest) -> Membership | None:
    public_id = request.session.get("active_organization")
    if not public_id:
        return None
    return membership_for_public_id(request.user, public_id)


def _developer_preview_context(
    request: HttpRequest,
) -> tuple[Organization, DeveloperPreviewMembership] | None:
    if not settings.DEVELOPER_PREVIEW_ENABLED:
        return None
    preview = request.session.get(DEVELOPER_PREVIEW_SESSION_KEY)
    if not isinstance(preview, dict):
        return None
    role = preview.get("role")
    if role not in Membership.Role.values:
        request.session.pop(DEVELOPER_PREVIEW_SESSION_KEY, None)
        return None
    organization = Organization.objects.filter(
        public_id=preview.get("organization"),
        status=Organization.Status.ACTIVE,
    ).first()
    if organization is None:
        request.session.pop(DEVELOPER_PREVIEW_SESSION_KEY, None)
        return None
    return organization, DeveloperPreviewMembership(role=role)
