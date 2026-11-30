"""KYC documents on Cloudinary (a host without a lasting disk): private, read back signed."""

import io
from unittest import mock

from django.test import override_settings

from apps.kyc import storage

PDF = b"%PDF-1.4 fictional test document"
CLOUD_KEYS = {
    "CLOUDINARY_CLOUD_NAME": "demo",
    "CLOUDINARY_API_KEY": "key",
    "CLOUDINARY_API_SECRET": "secret",
    "CLOUDINARY_FOLDER": "bitebox",
}


@override_settings(**CLOUD_KEYS)
def test_a_document_is_a_private_cloudinary_file_read_back_through_a_signed_link() -> None:
    with mock.patch("cloudinary.uploader.upload") as upload:
        name, content_type = storage.save(PDF)
    assert content_type == "application/pdf"
    assert name.startswith("cld:bitebox/kyc/")
    assert name.endswith(".pdf")
    assert len(name) <= storage.MAX_NAME
    kwargs = upload.call_args.kwargs
    assert (kwargs["type"], kwargs["resource_type"]) == ("authenticated", "raw")

    with (
        mock.patch("cloudinary.utils.private_download_url", return_value="https://signed") as url,
        mock.patch("urllib.request.urlopen", return_value=io.BytesIO(PDF)),
    ):
        assert storage.read(name) == PDF
    assert url.call_args.args[0] == name.removeprefix("cld:")

    with mock.patch("cloudinary.uploader.destroy") as destroy:
        storage.delete(name)
    assert destroy.call_args.args[0] == name.removeprefix("cld:")


@override_settings(**{**CLOUD_KEYS, "CLOUDINARY_FOLDER": "x" * 60})
def test_a_long_folder_name_still_fits_the_column() -> None:
    with mock.patch("cloudinary.uploader.upload"):
        name, _ = storage.save(PDF)
    assert name.startswith("cld:kyc/")
    assert len(name) <= storage.MAX_NAME


@override_settings(**CLOUD_KEYS)
def test_an_unreachable_cloudinary_reads_as_missing() -> None:
    with (
        mock.patch("cloudinary.utils.private_download_url", return_value="https://signed"),
        mock.patch("urllib.request.urlopen", side_effect=OSError("offline")),
    ):
        assert storage.read("cld:bitebox/kyc/gone.pdf") is None
