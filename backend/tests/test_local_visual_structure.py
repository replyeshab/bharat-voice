import json

from app.services.local_visual_understanding import _normalise_model_response


def test_visual_response_preserves_structured_diagram_nodes_and_edges():
    payload = {
        "description": "A block diagram with two labelled components.",
        "visible_labels": ["Input", "Filter"],
        "nodes": [
            {"id": "n1", "label": "Input", "kind": "block"},
            {"id": "n2", "label": "Filter", "kind": "block"},
        ],
        "edges": [
            {
                "from": "n1",
                "to": "n2",
                "label": "signal",
                "direction": "forward",
                "visual_evidence": "A visible arrow connects Input to Filter.",
            }
        ],
        "uncertainties": [],
    }

    result = _normalise_model_response(json.dumps(payload), "visual_description")

    assert result["diagram_nodes"] == [
        {"id": "n1", "label": "Input", "kind": "block"},
        {"id": "n2", "label": "Filter", "kind": "block"},
    ]
    assert result["diagram_edges"] == [
        {
            "from": "n1",
            "to": "n2",
            "visual_evidence": "A visible arrow connects Input to Filter.",
            "label": "signal",
            "direction": "forward",
        }
    ]


def test_visual_response_discards_edges_with_unknown_node_ids():
    payload = {
        "description": "A diagram with one component.",
        "nodes": [{"id": "n1", "label": "Input"}],
        "edges": [
            {
                "from": "n1",
                "to": "missing",
                "visual_evidence": "A purported connector.",
            }
        ],
        "uncertainties": [],
    }

    result = _normalise_model_response(json.dumps(payload), "visual_description")

    assert result["diagram_edges"] == []
    assert any("missing or invalid nodes" in item for item in result["uncertainties"])
