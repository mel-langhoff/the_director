from unittest.mock import patch
from the_director.makeup import compare_faces


@patch("the_director.makeup.subprocess.run")
def test_compare_faces(mock_run, tmp_path):
    mock_run.return_value.stdout = '{"status": "manual_review"}'

    result = compare_faces(
        "source.png",
        "stencil.png",
        tmp_path / "comparison"
    )

    assert result["status"] == "manual_review"
    mock_run.assert_called_once()