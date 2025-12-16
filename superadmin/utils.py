from django.conf import settings


def build_file_url(request, file_field):
    """
    ✅ Safely build an absolute URL for uploaded file or image fields.

    - Works for both ImageField and FileField.
    - Handles missing file gracefully (returns None).
    - Builds full URL using request if available, otherwise falls back to SITE_URL.
    """
    if not file_field:
        return None

    # Get file URL (relative to MEDIA_URL)
    if hasattr(file_field, "url"):
        file_url = file_field.url
    else:
        file_url = str(file_field)

    # Build full absolute URL
    if request is not None:
        try:
            return request.build_absolute_uri(file_url)
        except Exception:
            pass

    # Fallback to SITE_URL if defined in settings
    base_url = getattr(settings, "SITE_URL", "")
    if base_url:
        return f"{base_url.rstrip('/')}{file_url}"
    return file_url
