from django.contrib.auth.signals import user_logged_in
from drf_spectacular.utils import extend_schema
from rest_framework import generics, mixins, status, viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from .models import AuditLog, CustomUser
from .permissions import IsHRManager, IsSuperAdmin
from .serializers import AuditLogSerializer, LoginSerializer, LogoutSerializer, UserSerializer


class LoginView(TokenObtainPairView):
    """تسجيل الدخول والحصول على JWT."""
    serializer_class = LoginSerializer
    throttle_scope = "login"

    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        if response.status_code == 200:
            user = CustomUser.objects.get(username=request.data.get("username"))
            user.last_login_ip = getattr(request, "client_ip", None)
            user.save(update_fields=["last_login_ip"])
            user_logged_in.send(sender=CustomUser, request=request, user=user)
            AuditLog.objects.create(user=user, action="LOGIN", model_name="auth", object_id=user.pk,
                                    ip_address=user.last_login_ip, description="تسجيل دخول")
        return response


class LogoutView(APIView):
    """تسجيل الخروج بإبطال refresh token."""
    permission_classes = [IsAuthenticated]

    @extend_schema(request=LogoutSerializer, responses={205: None})
    def post(self, request):
        s = LogoutSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        try:
            RefreshToken(s.validated_data["refresh"]).blacklist()
        except TokenError:
            return Response({"detail": "التوكن غير صالح أو منتهي"}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"detail": "تم تسجيل الخروج بنجاح"}, status=status.HTTP_205_RESET_CONTENT)


class MeView(generics.RetrieveUpdateAPIView):
    """بيانات المستخدم الحالي."""
    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "patch"]

    def get_object(self):
        return self.request.user


class UserViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin,
                  mixins.UpdateModelMixin, viewsets.GenericViewSet):
    """إدارة المستخدمين (مدير النظام فقط)."""
    queryset = CustomUser.objects.all().select_related("branch", "department")
    serializer_class = UserSerializer
    permission_classes = [IsSuperAdmin]
    filterset_fields = ["role", "branch", "department", "is_active"]
    search_fields = ["username", "first_name", "last_name", "email", "phone"]


class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    """سجل المراجعة (قراءة فقط)."""
    queryset = AuditLog.objects.select_related("user")
    serializer_class = AuditLogSerializer
    permission_classes = [IsHRManager]
    filterset_fields = ["action", "model_name", "user"]
    search_fields = ["description", "model_name"]

    def get_queryset(self):
        qs = super().get_queryset()
        p = self.request.query_params
        if p.get("from_date"):
            qs = qs.filter(timestamp__date__gte=p["from_date"])
        if p.get("to_date"):
            qs = qs.filter(timestamp__date__lte=p["to_date"])
        return qs
