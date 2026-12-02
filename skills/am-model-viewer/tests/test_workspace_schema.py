"""workspace_model.validate_model reads the new and the old schema name (rename of am-bim-viewer)."""
import copy
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import workspace_model  # noqa: E402

MODEL = {
    "units": "ft",
    "source": {"title": "Project A", "view": "3D View"},
    "elements": [{
        "id": 1, "category": "Walls", "name": "Wall A",
        "mesh": {"vertices": [0, 0, 0, 1, 0, 0, 0, 1, 0], "indices": [0, 1, 2]},
    }],
}


def model(schema):
    data = copy.deepcopy(MODEL)
    data["schema"] = schema
    return data


def test_new_schema_validates():
    workspace_model.validate_model(model("am-model-viewer/1"))


def test_old_schema_file_still_validates(tmp_path):
    # An export made before the rename, read back from a file as the workspace does.
    path = tmp_path / "old-export.json"
    path.write_text(json.dumps(model("am-bim-viewer/1")), encoding="utf-8")
    workspace_model.validate_model(json.loads(path.read_text(encoding="utf-8")))


@pytest.mark.parametrize("schema", [None, "", "am-model-viewer/2", "am-bim-viewer/2", "other/1"])
def test_unknown_schema_is_refused(schema):
    with pytest.raises(ValueError):
        workspace_model.validate_model(model(schema))
