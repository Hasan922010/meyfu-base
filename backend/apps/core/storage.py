"""S3 / MinIO saqlagichi uchun Nginx proxy URL adapteri."""
from __future__ import annotations

from django.conf import settings
from storages.backends.s3 import S3Storage


class ProxiedS3Storage(S3Storage):
    """Ichki Docker S3 URL (`http://minio:9000/...`) ni brauzer ko'ra oladigan proxy yo'liga moslaydi."""

    def url(self, name, parameters=None, expire=None, http_method=None):
        signed = super().url(
            name, parameters=parameters, expire=expire, http_method=http_method
        )
        public_prefix = getattr(settings, "AWS_S3_PUBLIC_PREFIX", "").rstrip("/")
        endpoint = getattr(settings, "AWS_S3_ENDPOINT_URL", "").rstrip("/")
        if public_prefix and endpoint and signed.startswith(endpoint):
            return f"{public_prefix}{signed[len(endpoint):]}"
        return signed
