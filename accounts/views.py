from drf_spectacular.utils import OpenApiExample, OpenApiResponse, extend_schema
from rest_framework import generics, permissions
from rest_framework.throttling import ScopedRateThrottle
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from .serializers import RegisterSerializer, UserSerializer


@extend_schema(
    tags=["auth"],
    summary="Register as a customer",
    description=(
        "Creates a **customer** account. The role cannot be chosen: "
        "technicians and managers are created by staff in the admin. "
        "Passwords must pass Django's password rules, and emails must be "
        "unique (capital letters are ignored)."
    ),
    auth=[],
    examples=[
        OpenApiExample(
            "New customer",
            value={
                "username": "nora",
                "email": "nora@example.com",
                "password": "Blue-kettle-2026!",
                "first_name": "Nora",
                "last_name": "Ivanova",
            },
            request_only=True,
        )
    ],
    responses={
        201: RegisterSerializer,
        400: OpenApiResponse(description="Invalid data, weak password or email in use."),
    },
)
class RegisterView(generics.CreateAPIView):
    """POST /api/v1/auth/register/ — create a customer account."""

    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"
    # Registering needs no token; skipping authentication also means an
    # expired token in the header does not block sign-up.
    authentication_classes = []


@extend_schema(
    tags=["auth"],
    summary="Log in (get JWT tokens)",
    description=(
        "Returns an `access` token (valid 30 minutes) and a `refresh` token "
        "(valid 1 day). Send the access token as `Authorization: Bearer <token>`. "
        "In Swagger UI, click **Authorize** and paste the access token."
    ),
    examples=[
        OpenApiExample(
            "Demo manager",
            value={"username": "demo_manager", "password": "demo-pass-2026"},
            request_only=True,
        )
    ],
)
class LoginView(TokenObtainPairView):
    # Stricter limit than other endpoints: slows down password guessing.
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"


@extend_schema(
    tags=["auth"],
    summary="Refresh the access token",
    description="Exchange a refresh token for a new access token.",
)
class RefreshView(TokenRefreshView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"


@extend_schema(tags=["auth"])
class MeView(generics.RetrieveUpdateAPIView):
    """GET / PATCH /api/v1/auth/me/ — the signed-in user's own profile."""

    serializer_class = UserSerializer
    http_method_names = ["get", "patch", "head", "options"]

    def get_object(self):
        return self.request.user

    @extend_schema(summary="Get my profile")
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(
        summary="Update my name or email",
        description="`username` and `role` are read-only and ignored if sent.",
    )
    def patch(self, request, *args, **kwargs):
        return super().patch(request, *args, **kwargs)
