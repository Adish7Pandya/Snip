"""Generate and store link QR images in MinIO."""

import hashlib
from io import BytesIO

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from qrcode import QRCode
from qrcode.image.svg import SvgPathImage

from app.core.config import (
    MINIO_ACCESS_KEY,
    MINIO_BUCKET,
    MINIO_ENDPOINT,
    MINIO_SECRET_KEY,
    MINIO_SECURE,
    SHORT_BASE_URL,
)


class QRStorageError(Exception):
    pass


def get_qr_image(company_id, link_id, code, file_format):
    if not MINIO_ENDPOINT or not MINIO_ACCESS_KEY or not MINIO_SECRET_KEY:
        raise QRStorageError("MinIO settings are missing from Backend/.env")
    try:
        scheme = "https" if MINIO_SECURE else "http"
        client = boto3.client(
            "s3",
            endpoint_url=f"{scheme}://{MINIO_ENDPOINT}",
            aws_access_key_id=MINIO_ACCESS_KEY,
            aws_secret_access_key=MINIO_SECRET_KEY,
            region_name="us-east-1",
            config=Config(
                signature_version="s3v4",
                s3={"addressing_style": "path"},
            ),
        )
        try:
            client.head_bucket(Bucket=MINIO_BUCKET)
        except ClientError as error:
            if error.response.get("ResponseMetadata", {}).get("HTTPStatusCode") == 404:
                raise QRStorageError(
                    f"MinIO bucket '{MINIO_BUCKET}' does not exist"
                ) from error
            raise

        short_url = f"{SHORT_BASE_URL}/{code}"
        version = hashlib.sha256(short_url.encode()).hexdigest()[:12]
        object_name = f"qrcodes/{company_id}/{link_id}/{version}.{file_format}"
        try:
            saved = client.get_object(Bucket=MINIO_BUCKET, Key=object_name)
        except ClientError as error:
            error_code = error.response.get("Error", {}).get("Code")
            status = error.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
            missing = error_code in {"NoSuchKey", "NoSuchObject", "NotFound", "404"}
            if not missing and status != 404:
                raise
        else:
            body = saved["Body"]
            try:
                return body.read()
            finally:
                body.close()

        image = _make_qr(short_url, file_format)
        content_type = "image/png" if file_format == "png" else "image/svg+xml"
        client.put_object(
            Bucket=MINIO_BUCKET,
            Key=object_name,
            Body=image,
            ContentType=content_type,
        )
        return image
    except QRStorageError:
        raise
    except (BotoCoreError, ClientError, OSError, ValueError) as error:
        raise QRStorageError("Could not read or write the QR image in MinIO") from error


def _make_qr(value, file_format):
    qr = QRCode(box_size=8, border=2)
    qr.add_data(value)
    qr.make(fit=True)
    if file_format == "svg":
        image = qr.make_image(image_factory=SvgPathImage)
    else:
        image = qr.make_image(fill_color="#172554", back_color="#ffffff")
    output = BytesIO()
    image.save(output)
    return output.getvalue()
