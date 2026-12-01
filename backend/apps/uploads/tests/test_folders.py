"""Uploaded images go to a Cloudinary sub-folder per purpose (under CLOUDINARY_FOLDER)."""

from unittest import mock

from django.test import override_settings

from apps.uploads import views
from apps.uploads.storage import CloudinaryStorage


def test_each_upload_names_its_folder() -> None:
    assert views.AvatarUploadView.folder == "user-profile-image"
    assert views.CategoryImageUploadView.folder == "category-image"
    assert views.ImageUploadView.folder == "restaurant-image"
    assert views.MenuImageUploadView.folder == "menu-image"
    assert views.ReviewImageUploadView.folder == "review-image"
    # Dish photos: the same people as restaurant photos.
    assert views.MenuImageUploadView.permission_classes == views.ImageUploadView.permission_classes


@override_settings(CLOUDINARY_FOLDER="bitebox", CLOUDINARY_CLOUD_NAME="demo")
def test_cloudinary_uploads_into_the_sub_folder() -> None:
    upload = mock.patch("cloudinary.uploader.upload", return_value={"public_id": "p", "version": 1})
    with (
        upload as up,
        mock.patch("cloudinary.utils.cloudinary_url", return_value=("https://x", {})),
    ):
        CloudinaryStorage().save(b"png", "png", "review-image")
    assert up.call_args.kwargs["folder"] == "bitebox/review-image"
