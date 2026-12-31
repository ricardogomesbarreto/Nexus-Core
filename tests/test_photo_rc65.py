import io

import pytest

from nexus.vision.local import LocalVision


@pytest.mark.parametrize("size,orientation,expected", [
    ((3200, 1800), 1, (1536, 864)),
    ((1800, 3200), 1, (864, 1536)),
    ((3200, 1800), 6, (864, 1536)),
    ((801, 401), 1, (801, 401)),
])
def test_rectangular_jpeg_decode(monkeypatch, size, orientation, expected):
    Image = pytest.importorskip("PIL.Image")
    from PIL import JpegImagePlugin
    original = JpegImagePlugin.JpegImageFile.draft
    decoded = []

    def record(image, mode, target):
        result = original(image, mode, target)
        decoded.append(image.size)
        return result

    monkeypatch.setattr(JpegImagePlugin.JpegImageFile, "draft", record)
    data = io.BytesIO()
    exif = Image.Exif()
    exif[274] = orientation
    with Image.new("RGB", size, "red") as photo:
        photo.save(data, "JPEG", exif=exif)
    with Image.open(io.BytesIO(LocalVision._normalize_image(data.getvalue()))) as output:
        assert output.size == expected
        assert output.getpixel((0, 0))[0] > 240
        assert not output.getexif()
    if max(size) > 1536:
        assert decoded[0] == tuple(side // 2 for side in size)
    else:
        assert not decoded
