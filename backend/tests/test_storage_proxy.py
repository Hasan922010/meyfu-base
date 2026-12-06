from unittest.mock import patch

from apps.core.storage import ProxiedS3Storage


def test_proxied_s3_storage_rewrites_internal_endpoint_prefix(settings):
    settings.AWS_S3_ENDPOINT_URL = "http://minio:9000"
    settings.AWS_S3_PUBLIC_PREFIX = "/s3"
    signed = (
        "http://minio:9000/meyfu-media/products/a.jpg"
        "?AWSAccessKeyId=k&Signature=sig&Expires=999"
    )
    with patch("storages.backends.s3.S3Storage.url", return_value=signed):
        storage = ProxiedS3Storage()
        assert storage.url("products/a.jpg") == (
            "/s3/meyfu-media/products/a.jpg"
            "?AWSAccessKeyId=k&Signature=sig&Expires=999"
        )


def test_proxied_s3_storage_keeps_original_without_public_prefix(settings):
    settings.AWS_S3_ENDPOINT_URL = "https://s3.amazonaws.com"
    settings.AWS_S3_PUBLIC_PREFIX = ""
    signed = "https://s3.amazonaws.com/bucket/a.jpg?X-Amz-Signature=1"
    with patch("storages.backends.s3.S3Storage.url", return_value=signed):
        storage = ProxiedS3Storage()
        assert storage.url("a.jpg") == signed
