from rest_framework import serializers
from admin_panel.models import Admin
from authentication.models import User
from superadmin.utils import build_file_url  # adjust import path

class AdminSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source='user.first_name', read_only=True)
    email = serializers.EmailField(source='user.email', read_only=True)
    date_joined = serializers.DateTimeField(source='user.date_joined', read_only=True)
    user_role = serializers.CharField(source='user.role', read_only=True)
    is_active = serializers.BooleanField(source='user.is_active', read_only=True)
    manager_email = serializers.SerializerMethodField()
    passport_photo = serializers.SerializerMethodField()
    signature_photo = serializers.SerializerMethodField()

    class Meta:
        model = Admin
        fields = [
            "id", "name", "email", "company_name", "circle",
            "user_role", "is_active", "passport_photo",
            "signature_photo", "date_joined", "manager_email"
        ]

    def get_manager_email(self, obj):
        return obj.manager.email if obj.manager else None

    def get_passport_photo(self, obj):
        request = self.context.get("request")
        return build_file_url(request, obj.passport_photo)

    def get_signature_photo(self, obj):
        request = self.context.get("request")
        return build_file_url(request, obj.signature_photo)
