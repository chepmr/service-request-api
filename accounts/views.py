from rest_framework import generics, permissions

from .serializers import RegisterSerializer, UserSerializer


class RegisterView(generics.CreateAPIView):
    """POST /api/v1/auth/register/ — create a customer account."""

    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]
    # Registering needs no token; skipping authentication also means an
    # expired token in the header does not block sign-up.
    authentication_classes = []


class MeView(generics.RetrieveUpdateAPIView):
    """GET / PATCH /api/v1/auth/me/ — the signed-in user's own profile."""

    serializer_class = UserSerializer
    http_method_names = ["get", "patch", "head", "options"]

    def get_object(self):
        return self.request.user
