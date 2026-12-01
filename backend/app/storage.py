"""MinIO object storage helpers. Every object of a user lives under users/<user_id>/."""

from flask import current_app
from minio import Minio
from minio.deleteobjects import DeleteObject


def get_client() -> Minio:
    cfg = current_app.config
    return Minio(
        cfg["MINIO_ENDPOINT"],
        access_key=cfg["MINIO_ACCESS_KEY"],
        secret_key=cfg["MINIO_SECRET_KEY"],
        secure=cfg["MINIO_SECURE"],
    )


def user_prefix(user_id: int) -> str:
    return f"users/{user_id}/"


def delete_user_objects(user_id: int) -> int:
    """Remove every stored file of a user (SEC-8). Returns the number of objects deleted."""
    client, bucket = get_client(), current_app.config["MINIO_BUCKET"]
    objects = [
        DeleteObject(o.object_name)
        for o in client.list_objects(bucket, prefix=user_prefix(user_id), recursive=True)
    ]
    if objects:
        errors = list(client.remove_objects(bucket, objects))
        if errors:
            raise RuntimeError(f"{len(errors)} objects could not be deleted")
    return len(objects)


def put_bytes(key: str, data: bytes, content_type: str) -> None:
    import io

    get_client().put_object(
        current_app.config["MINIO_BUCKET"], key, io.BytesIO(data), len(data),
        content_type=content_type,
    )  # fmt: skip


def get_bytes(key: str) -> bytes:
    response = get_client().get_object(current_app.config["MINIO_BUCKET"], key)
    try:
        return response.read()
    finally:
        response.close()
        response.release_conn()
